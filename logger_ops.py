import csv
import glob
import os
from datetime import datetime, date


LOG_DIR = os.path.join(os.path.dirname(__file__), "logs")
os.makedirs(LOG_DIR, exist_ok=True)

CAMPOS = [
    "data", "hora", "ativo", "sinal", "valor",
    "resultado", "win_valor", "banca_apos",
    "rsi", "bollinger", "macd", "adx", "regime", "padrao_vela", "fibonacci",
    "soros_nivel", "sessao",
]


def _arquivo_hoje() -> str:
    return os.path.join(LOG_DIR, f"operacoes_{date.today().isoformat()}.csv")


def _garantir_cabecalho(arquivo: str):
    if not os.path.exists(arquivo) or os.path.getsize(arquivo) == 0:
        with open(arquivo, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=CAMPOS)
            writer.writeheader()


def registrar_operacao(
    ativo: str,
    sinal: str,
    valor: float,
    ganhou: bool,
    win_valor: float,
    banca_apos: float,
    detalhes: dict,
    soros_nivel: int,
    sessao: str,
):
    arquivo = _arquivo_hoje()
    _garantir_cabecalho(arquivo)

    agora = datetime.now()
    linha = {
        "data": agora.strftime("%Y-%m-%d"),
        "hora": agora.strftime("%H:%M:%S"),
        "ativo": ativo,
        "sinal": sinal,
        "valor": valor,
        "resultado": "GANHOU" if ganhou else "PERDEU",
        "win_valor": round(win_valor, 2),
        "banca_apos": round(banca_apos, 2),
        "rsi": detalhes.get("rsi", ""),
        "bollinger": detalhes.get("bollinger", ""),
        "macd": detalhes.get("macd", ""),
        "adx": detalhes.get("adx", ""),
        "regime": detalhes.get("regime", ""),
        "padrao_vela": detalhes.get("padrao_vela", ""),
        "fibonacci": detalhes.get("fibonacci", ""),
        "soros_nivel": soros_nivel,
        "sessao": sessao,
    }

    with open(arquivo, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CAMPOS)
        writer.writerow(linha)


def relatorio_diario() -> str:
    arquivo = _arquivo_hoje()
    if not os.path.exists(arquivo):
        return "Nenhuma operacao registrada hoje."

    with open(arquivo, "r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    if not rows:
        return "Nenhuma operacao registrada hoje."

    total = len(rows)
    ganhos = sum(1 for r in rows if r["resultado"] == "GANHOU")
    perdas = total - ganhos
    win_rate = (ganhos / total * 100) if total > 0 else 0

    lucro = sum(float(r["win_valor"]) for r in rows)
    banca_final = float(rows[-1]["banca_apos"]) if rows else 0

    linhas = [
        "=" * 50,
        f"  RELATORIO DO DIA - {date.today().isoformat()}",
        "=" * 50,
        f"  Operacoes : {total}",
        f"  Ganhos    : {ganhos}",
        f"  Perdas    : {perdas}",
        f"  Win Rate  : {win_rate:.1f}%",
        f"  Resultado : R${lucro:+.2f}",
        f"  Banca     : R${banca_final:.2f}",
        "=" * 50,
    ]
    return "\n".join(linhas)


def _carregar_historico() -> list[dict]:
    """Le TODOS os CSVs de operacoes (historico acumulado de todos os dias)."""
    rows = []
    for arq in sorted(glob.glob(os.path.join(LOG_DIR, "operacoes_*.csv"))):
        try:
            with open(arq, "r", encoding="utf-8") as f:
                rows.extend(list(csv.DictReader(f)))
        except Exception:
            continue
    return rows


def _winrate(rows: list[dict]) -> tuple[int, int, float, float]:
    """Retorna (total, ganhos, win_rate%, lucro)."""
    total = len(rows)
    if total == 0:
        return 0, 0, 0.0, 0.0
    ganhos = sum(1 for r in rows if r.get("resultado") == "GANHOU")
    lucro = sum(float(r.get("win_valor") or 0) for r in rows)
    return total, ganhos, ganhos / total * 100, lucro


def _faixa_adx(valor: str) -> str:
    try:
        a = float(valor)
    except (TypeError, ValueError):
        return "?"
    if a < 20:
        return "< 20"
    if a < 25:
        return "20-25"
    if a < 35:
        return "25-35"
    return "35+"


def _bloco(titulo: str, grupos: dict) -> list[str]:
    """Monta um bloco de relatorio ordenado por win rate (so com amostra >= 3)."""
    linhas = [f"  {titulo}", "  " + "-" * 46]
    itens = []
    for chave, rows in grupos.items():
        total, ganhos, wr, lucro = _winrate(rows)
        if total < 3:
            continue  # amostra pequena demais para confiar
        itens.append((wr, chave, total, ganhos, lucro))
    if not itens:
        linhas.append("  (amostra insuficiente — precisa de 3+ trades por grupo)")
        return linhas
    for wr, chave, total, ganhos, lucro in sorted(itens, reverse=True):
        marca = "OK " if wr >= 56 else ("== " if wr >= 50 else "RUIM")
        linhas.append(f"  {marca} {chave:<14} {wr:5.1f}%  ({ganhos}/{total})  R${lucro:+.2f}")
    return linhas


def relatorio_estatisticas() -> str:
    """
    Analise acumulada de TODO o historico:
    - Win rate por indicador (qual sinal acerta mais)
    - Win rate por faixa de ADX (qual forca de tendencia funciona)
    - Win rate por ativo (quais pares dao lucro)
    Marca OK (>=56%, lucrativo), == (50-56%, neutro), RUIM (<50%, prejuizo).
    """
    rows = _carregar_historico()
    total, ganhos, wr, lucro = _winrate(rows)

    if total == 0:
        return "Sem historico de operacoes ainda."

    out = [
        "=" * 50,
        "  ESTATISTICAS ACUMULADAS (todo o historico)",
        "=" * 50,
        f"  Total: {total} trades | Win Rate: {wr:.1f}% | Resultado: R${lucro:+.2f}",
        f"  (ponto de equilibrio com payout 80% = 55.6%)",
        "",
    ]

    # Por indicador: agrupa trades em que o indicador concordou com o sinal da entrada
    indicadores = {
        "RSI": "rsi", "Bollinger": "bollinger", "MACD": "macd",
        "Vela": "padrao_vela", "Fibonacci": "fibonacci",
    }
    grupos_ind = {}
    for nome, campo in indicadores.items():
        concordaram = [r for r in rows if r.get(campo) and r.get(campo) == r.get("sinal")]
        grupos_ind[nome] = concordaram
    out += _bloco("POR INDICADOR (quando ele apontou a direcao da entrada)", grupos_ind)
    out.append("")

    # Por faixa de ADX
    grupos_adx = {}
    for r in rows:
        grupos_adx.setdefault(_faixa_adx(r.get("adx")), []).append(r)
    out += _bloco("POR FORCA DE TENDENCIA (ADX)", grupos_adx)
    out.append("")

    # Por ativo (top piores e melhores)
    grupos_ativo = {}
    for r in rows:
        grupos_ativo.setdefault(r.get("ativo", "?"), []).append(r)
    out += _bloco("POR ATIVO", grupos_ativo)

    out.append("=" * 50)
    return "\n".join(out)
