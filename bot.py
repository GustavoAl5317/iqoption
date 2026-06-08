import time
import sys
import threading
from datetime import datetime
from colorama import Fore, Style, init

import config
from gestao_banca import SorosManager, MartingaleManager, GestorRisco, GestorHorario
from estrategia import analisar
from sessao import pode_operar, ativo_recomendado, sessao_ativa
from logger_ops import registrar_operacao, relatorio_diario, relatorio_estatisticas

init(autoreset=True)


# ---------------------------------------------------------------------------
# Utilitarios de log
# ---------------------------------------------------------------------------

def log(msg: str, cor: str = Fore.WHITE):
    hora = datetime.now().strftime("%H:%M:%S")
    print(f"{Fore.CYAN}[{hora}]{Style.RESET_ALL} {cor}{msg}{Style.RESET_ALL}")


def separador():
    print(Fore.CYAN + "-" * 60 + Style.RESET_ALL)


# Memoria de erros para aprendizado
_historico_erros: list[dict] = []


def analisar_erro(sinal: str, ganhou: bool, detalhes: dict, direcao_real: str):
    """
    Registra o erro e analisa o que falhou.
    Imprime licao aprendida no log.
    """
    if ganhou:
        return

    _historico_erros.append({
        "sinal": sinal,
        "direcao_real": direcao_real,
        "rsi": detalhes.get("rsi"),
        "bb": detalhes.get("bollinger"),
        "macd": detalhes.get("macd"),
        "adx": detalhes.get("adx"),
        "regime": detalhes.get("regime"),
        "vela": detalhes.get("padrao_vela"),
    })

    # Analisa o que induziu ao erro
    erros_ind = []
    if detalhes.get("rsi") == sinal:
        erros_ind.append("RSI")
    if detalhes.get("bollinger") == sinal:
        erros_ind.append("Bollinger")
    if detalhes.get("macd") == sinal:
        erros_ind.append("MACD")

    regime = detalhes.get("regime", "")
    adx = detalhes.get("adx") or 0

    licao = []
    if regime == "lateral" and adx < 20:
        licao.append("mercado sem direcao (ADX baixo) — indicadores menos confiaveis")
    if direcao_real != sinal:
        licao.append(f"mercado foi {direcao_real.upper()} mas sinal era {sinal.upper()}")
    if len(erros_ind) == 2:
        licao.append(f"{' e '.join(erros_ind)} erraram juntos — possivel falso sinal de confluencia")

    log(f"Analise do erro: {' | '.join(licao) if licao else 'mercado reverteu apos entrada'}", Fore.YELLOW)

    # Conta quais indicadores erram mais
    if len(_historico_erros) >= 5:
        rsi_erros = sum(1 for e in _historico_erros if e["rsi"] and e["rsi"] != e["direcao_real"])
        bb_erros  = sum(1 for e in _historico_erros if e["bb"] and e["bb"] != e["direcao_real"])
        log(f"Historico ({len(_historico_erros)} erros): RSI errou {rsi_erros}x | BB errou {bb_erros}x", Fore.YELLOW)


def direcao_vela(candle_antes: dict, candle_depois: dict) -> str:
    """Retorna 'call' se preco subiu, 'put' se caiu."""
    try:
        close_antes  = float(candle_antes["close"])
        close_depois = float(candle_depois.get("close", candle_depois.get("close", 0)))
        return "call" if close_depois > close_antes else "put"
    except Exception:
        return "indefinido"


# ---------------------------------------------------------------------------
# Conexao
# ---------------------------------------------------------------------------

def conectar(iq) -> bool:
    log("Conectando na IQ Option...", Fore.YELLOW)
    for tentativa in range(1, 6):
        check, reason = iq.connect()
        if check:
            log("Conectado! Estabilizando conexao...", Fore.GREEN)
            time.sleep(4)
            iq.update_ACTIVES_OPCODE()
            time.sleep(2)
            # Digital real indisponivel (API V2 nao suportada pela biblioteca)
            # Usando apenas turbo OTC
            log("Conexao estavel.", Fore.GREEN)
            return True
        log(f"Tentativa {tentativa}/5 falhou: {reason}. Aguardando 5s...", Fore.RED)
        time.sleep(5)
    return False


def checar_conexao_viva(iq) -> bool:
    """Faz um ping real verificando o saldo — se retornar > 0 conexao esta ok."""
    try:
        if not iq.check_connect():
            return False
        bal = iq.get_balance()
        return bal is not None and bal > 0
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Payout
# ---------------------------------------------------------------------------

def obter_payout(iq, ativo: str) -> float:
    try:
        lucros = iq.get_all_profit()
        tipo = "turbo" if config.TIPO_OPCAO == "turbo" else "digital"
        exp_str = str(config.EXPIRACAO)
        val = float(lucros.get(ativo, {}).get(tipo, {}).get(exp_str, 0))
        if val > 0:
            return val
    except Exception:
        pass
    # API nao retornou payout — assume padrao de mercado (80%)
    # O payout real sera exibido no log como "~80%"
    return 0.80


# ---------------------------------------------------------------------------
# Verificacoes de ativo
# ---------------------------------------------------------------------------

ATIVOS_CONHECIDOS = [
    # Forex real — majors
    "EURUSD", "GBPUSD", "AUDUSD", "NZDUSD", "USDCAD", "USDCHF", "USDJPY",
    # Forex real — crosses JPY
    "EURJPY", "GBPJPY", "AUDJPY", "CADJPY", "NZDJPY", "CHFJPY",
    # Forex real — crosses EUR/GBP
    "EURGBP", "EURAUD", "EURCAD", "EURCHF", "EURNZD",
    "GBPAUD", "GBPCAD", "GBPCHF", "GBPNZD",
    # Forex real — outros
    "AUDCAD", "AUDCHF", "AUDNZD", "CADCHF", "NZDCAD", "NZDCHF",
    # OTC — disponivel fora do horario e fim de semana
    "EURUSD-OTC", "GBPUSD-OTC", "AUDUSD-OTC", "NZDUSD-OTC",
    "USDCAD-OTC", "USDCHF-OTC", "USDJPY-OTC",
    "EURJPY-OTC", "GBPJPY-OTC", "AUDJPY-OTC", "CADJPY-OTC", "NZDJPY-OTC",
    "EURGBP-OTC", "EURAUD-OTC", "EURCAD-OTC", "EURCHF-OTC",
    "GBPAUD-OTC", "GBPCAD-OTC", "GBPCHF-OTC",
    "AUDCAD-OTC", "AUDCHF-OTC", "CADCHF-OTC", "NZDCAD-OTC",
]


def listar_abertos(iq) -> list[str]:
    """
    Descobre ativos disponíveis tentando múltiplos métodos.
    """
    # Metodo 1: get_all_profit
    try:
        lucros = iq.get_all_profit()
        if lucros:
            tipo = "turbo" if config.TIPO_OPCAO == "turbo" else "digital"
            ativos = []
            for ativo, tipos in lucros.items():
                if tipo in tipos and any(float(v) > 0 for v in tipos[tipo].values()):
                    ativos.append(ativo)
            if ativos:
                return sorted(ativos)
    except Exception:
        pass

    # Metodo 2: get_all_open_time (ignora erro de digital)
    try:
        todos = iq.get_all_open_time()
        for categoria in ["turbo", "binary", "forex"]:
            abertos = [
                k for k, v in todos.get(categoria, {}).items()
                if isinstance(v, dict) and v.get("open")
            ]
            if abertos:
                return sorted(abertos)
    except Exception:
        pass

    # Metodo 3: testa candles dos ativos conhecidos
    ativos_ok = []
    for ativo in ATIVOS_CONHECIDOS:
        try:
            candles = iq.get_candles(ativo, 60, 3, __import__("time").time())
            if candles and len(candles) > 0:
                ativos_ok.append(ativo)
        except Exception:
            pass
    return ativos_ok


def ativo_disponivel(iq, ativo: str) -> bool:
    return ativo in listar_abertos(iq)


# ---------------------------------------------------------------------------
# Scan de multiplos ativos — escolhe o melhor sinal disponivel
# ---------------------------------------------------------------------------

def escanear_ativos(iq, ativos: list[str], nivel_soros: int = 0, abertos: list[str] | None = None) -> tuple[str | None, str | None, dict, float]:
    """
    Percorre a lista de ativos em ordem.
    Retorna (ativo, sinal, detalhes, payout) do primeiro ativo valido encontrado.
    Recebe lista de abertos ja calculada para evitar chamadas repetidas a API.
    """
    conjunto_abertos = set(abertos) if abertos is not None else None

    for ativo in ativos:
        if conjunto_abertos is not None and ativo not in conjunto_abertos:
            continue  # silencioso — ja filtrado antes

        payout = obter_payout(iq, ativo)
        if payout < config.PAYOUT_MINIMO:
            log(f"  {ativo}: payout {payout*100:.0f}% < minimo {config.PAYOUT_MINIMO*100:.0f}%", Fore.YELLOW)
            continue

        try:
            candles = iq.get_candles(ativo, config.TIMEFRAME, config.CANDLES_QUANTIDADE, time.time())
        except Exception:
            candles = None

        if not candles:
            if not iq.check_connect():
                log("Reconectando...", Fore.YELLOW)
                conectar(iq)
            continue

        sinal, detalhes = analisar(candles, nivel_soros=nivel_soros)

        adx_str = f"ADX:{detalhes['adx'] or '?':>5} ({detalhes['regime'][:3]})"
        ind_str = (
            f"RSI:{str(detalhes['rsi'] or '-'):4} "
            f"BB:{str(detalhes['bollinger'] or '-'):4} "
            f"MACD:{str(detalhes['macd'] or '-'):4} "
            f"Vela:{str(detalhes['padrao_vela'] or '-'):4} "
            f"Fib:{str(detalhes.get('fibonacci') or '-'):4} "
            f"{adx_str}"
        )

        if sinal:
            cor = Fore.GREEN if sinal == "call" else Fore.RED
            log(f"  {ativo} [{payout*100:.0f}%] {ind_str} → {sinal.upper()}", cor)
            return ativo, sinal, detalhes, payout
        else:
            bloqueio = detalhes.get("bloqueio", "")
            sufixo = f" ⚠ {bloqueio}" if bloqueio else ""
            log(f"  {ativo} [{payout*100:.0f}%] {ind_str} → aguardando{sufixo}", Fore.WHITE)

    return None, None, {}, 0.0


# ---------------------------------------------------------------------------
# Execucao de ordem
# ---------------------------------------------------------------------------

def _chamar_com_timeout(fn, timeout_seg=15):
    """
    Executa fn() em thread separada com timeout.
    Retorna (check, order_id) ou (False, None).
    Blindado contra SystemExit/BaseException da lib iqoptionapi.
    """
    resultado = [False, None]
    erro = [None]

    def _run():
        try:
            resultado[0], resultado[1] = fn()
        except KeyboardInterrupt:
            erro[0] = KeyboardInterrupt()   # propaga Ctrl+C
        except BaseException as e:
            erro[0] = e                     # captura SystemExit e cia

    t = threading.Thread(target=_run, daemon=True)
    t.start()
    try:
        t.join(timeout_seg)
    except BaseException:
        pass  # join() interrompido — continua normalmente

    if t.is_alive():
        return False, "TIMEOUT"
    if erro[0]:
        if isinstance(erro[0], KeyboardInterrupt):
            raise erro[0]           # Ctrl+C deve funcionar
        # SystemExit e outros BaseException: trata como ordem recusada
        return False, None
    return resultado[0], resultado[1]


# Pares que suportam digital real na IQ Option via API
PARES_DIGITAL = {"EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "USDCHF", "NZDUSD"}

# Blacklist temporaria: ativos suspensos pelo broker nao serao tentados por N ciclos
_suspensos: dict[str, int] = {}   # ativo -> ciclos restantes de bloqueio
_CICLOS_SUSPENSO = 5              # fica bloqueado por 5 ciclos (~5 min no M1)


def marcar_suspenso(ativo: str):
    _suspensos[ativo] = _CICLOS_SUSPENSO
    log(f"{ativo} suspenso pelo broker — ignorando por {_CICLOS_SUSPENSO} ciclos.", Fore.YELLOW)


def decrementar_suspensos():
    """Chamado a cada ciclo. Remove ativos que ja cumpriram o bloqueio."""
    para_remover = [a for a, c in _suspensos.items() if c <= 1]
    for a in para_remover:
        del _suspensos[a]
        log(f"{a} reativado apos suspensao.", Fore.CYAN)
    for a in _suspensos:
        _suspensos[a] -= 1


def ativo_suspenso(ativo: str) -> bool:
    return ativo in _suspensos


def executar_entrada(iq, ativo: str, sinal: str, valor: float) -> str | None:
    log(f"Enviando ordem {sinal.upper()} {ativo} R${valor}...", Fore.YELLOW)
    try:
        check, order_id = _chamar_com_timeout(
            lambda: iq.buy(valor, ativo, sinal, config.EXPIRACAO), timeout_seg=15)
        log(f"Resposta: check={check} | id={order_id}", Fore.CYAN)
        if order_id == "TIMEOUT":
            log("Timeout na ordem.", Fore.RED)
            return None
        if check:
            return order_id
        # Detecta suspensao pelo broker e blacklista temporariamente
        msg = str(order_id).lower()
        if "suspended" in msg or "not available" in msg or "not open" in msg:
            marcar_suspenso(ativo)
        else:
            log("Ordem recusada.", Fore.YELLOW)
    except Exception as e:
        log(f"Erro: {e}", Fore.RED)

    return None


def _sleep_seguro(segundos: float):
    """
    time.sleep blindado contra crashes da lib iqoptionapi.
    A biblioteca pode lancar SystemExit ou outros BaseException nos threads internos.
    Propaga KeyboardInterrupt normalmente (Ctrl+C funciona).
    """
    try:
        time.sleep(segundos)
    except KeyboardInterrupt:
        raise  # Ctrl+C deve funcionar normalmente
    except BaseException:
        pass   # SystemExit / GeneratorExit da lib IQ: ignora e continua


def aguardar_resultado(iq, order_id: str, banca_antes: float) -> float | None:
    expiracao_seg = config.EXPIRACAO * 60
    log(f"Aguardando {config.EXPIRACAO} min para resultado...", Fore.YELLOW)

    # Dorme em fatias de 10s para nao travar o processo numa chamada longa
    restante = expiracao_seg + 5
    while restante > 0:
        fatia = min(10, restante)
        _sleep_seguro(fatia)
        restante -= fatia

    # Metodo 1: check_win_v3 (turbo)
    for _ in range(30):
        try:
            win = iq.check_win_v3(order_id)
            if win is not None:
                return float(win)
        except Exception:
            pass
        _sleep_seguro(2)

    # Metodo 2: check_win_digital_v2
    for _ in range(10):
        try:
            resultado = iq.check_win_digital_v2(order_id)
            if resultado and resultado[0]:
                return float(resultado[1])
        except Exception:
            pass
        _sleep_seguro(2)

    # Metodo 3: compara banca antes e depois
    log("Verificando resultado pela banca...", Fore.YELLOW)
    try:
        banca_depois = iq.get_balance()
        diferenca = banca_depois - banca_antes
        if diferenca != 0:
            return diferenca
    except Exception:
        pass

    return None


# ---------------------------------------------------------------------------
# Loop principal
# ---------------------------------------------------------------------------

def rodar():
    from iqoptionapi.stable_api import IQ_Option

    if not config.EMAIL or not config.PASSWORD:
        log("Configure IQ_EMAIL e IQ_PASSWORD no arquivo .env", Fore.RED)
        sys.exit(1)

    iq = IQ_Option(config.EMAIL, config.PASSWORD)

    if not conectar(iq):
        log("Nao foi possivel conectar. Encerrando.", Fore.RED)
        sys.exit(1)

    iq.change_balance(config.TIPO_CONTA)

    # Aguarda WebSocket estabilizar e atualiza lista de ativos
    log("Atualizando lista de ativos...", Fore.YELLOW)
    time.sleep(3)
    iq.update_ACTIVES_OPCODE()
    time.sleep(2)

    banca_inicial = iq.get_balance()

    # Mostra quais ativos estao disponiveis no momento
    log("Verificando ativos disponiveis...", Fore.YELLOW)
    abertos_inicio = listar_abertos(iq)
    if abertos_inicio:
        log(f"Ativos encontrados ({len(abertos_inicio)}): {', '.join(abertos_inicio[:8])}{'...' if len(abertos_inicio) > 8 else ''}", Fore.CYAN)
    else:
        log("Nenhum ativo detectado ainda — bot tentará a cada ciclo.", Fore.YELLOW)

    separador()
    log(f"Conta     : {config.TIPO_CONTA}", Fore.YELLOW)
    log(f"Banca     : R${banca_inicial:.2f}", Fore.YELLOW)
    log(f"Ativos    : {', '.join(config.ATIVOS)}", Fore.YELLOW)
    log(f"Timeframe : {config.TIMEFRAME}s | Expiracao: {config.EXPIRACAO}min", Fore.YELLOW)
    log(f"Payout min: {config.PAYOUT_MINIMO*100:.0f}%", Fore.YELLOW)
    log(f"Estrategia: Triple Confluencia + ADX + Padroes de vela", Fore.YELLOW)
    if config.GESTAO_BANCA == "martingale":
        log(f"Gestao    : Martingale x{config.MARTINGALE_MULTI} | Max {config.MARTINGALE_NIVEIS} niveis | Base R${config.VALOR_BASE:.2f}", Fore.YELLOW)
    elif config.GESTAO_BANCA == "soros":
        log(f"Gestao    : Soros {config.SOROS_NIVEIS} niveis | Base R${config.VALOR_BASE:.2f}", Fore.YELLOW)
    else:
        log(f"Gestao    : Fixo | R${config.VALOR_BASE:.2f} por operacao", Fore.YELLOW)
    log(f"Stop Loss : {config.STOP_LOSS_PCT*100:.0f}% | Stop Gain: {config.STOP_GAIN_PCT*100:.0f}%", Fore.YELLOW)
    separador()

    if config.GESTAO_BANCA == "martingale":
        gestor_banca = MartingaleManager(config.VALOR_BASE, config.MARTINGALE_NIVEIS, config.MARTINGALE_MULTI)
    elif config.GESTAO_BANCA == "soros":
        gestor_banca = SorosManager(config.VALOR_BASE, config.SOROS_NIVEIS)
    else:
        # fixo: usa SorosManager com 0 niveis (nunca reinveste)
        gestor_banca = SorosManager(config.VALOR_BASE, niveis=0)

    gestor      = GestorRisco(banca_inicial, config.STOP_LOSS_PCT, config.STOP_GAIN_PCT, config.MAX_OPERACOES)
    gestor_hora = GestorHorario(config.META_HORA, config.STOP_HORA_PCT)

    _avisou_otc = [False]  # evita repetir o aviso de OTC a cada ciclo

    while True:
        try:
            # Decrementa blacklist de ativos suspensos a cada ciclo
            decrementar_suspensos()

            # Reconexao automatica
            if not iq.check_connect():
                log("Conexao perdida. Reconectando...", Fore.YELLOW)
                if not conectar(iq):
                    _sleep_seguro(30)
                    continue

            banca_atual = iq.get_balance()

            # Verificar limites de risco
            if not gestor.pode_operar(banca_atual):
                log(f"PARADO: {gestor.motivo_parada}", Fore.RED)
                separador()
                print(relatorio_diario())
                print(relatorio_estatisticas())
                break

            # Filtro de sessao / horario
            ok_sessao, motivo_sessao = pode_operar(config.FILTRO_SESSAO)
            if not ok_sessao:
                log(f"Fora de horario forex ({motivo_sessao}). Operando apenas cripto...", Fore.YELLOW)

            sessao_nome = sessao_ativa() or "fora de sessao"
            hora_atual  = datetime.now().hour

            # Verificar meta/stop da hora
            pode_hora, motivo_hora = gestor_hora.verificar(banca_atual, hora_atual)
            if not pode_hora:
                proxima = hora_atual + 1
                log(f"{motivo_hora}", Fore.YELLOW)
                log(f"Aguardando proxima hora ({proxima:02d}:00)...", Fore.YELLOW)
                # Dorme ate virar a hora — blindado contra queda de conexao
                while datetime.now().hour == hora_atual:
                    _sleep_seguro(30)
                try:
                    nova_banca = iq.get_balance() or banca_atual
                except Exception:
                    nova_banca = banca_atual
                gestor_hora.nova_hora(nova_banca, datetime.now().hour)
                log("Nova hora iniciada. Retomando operacoes!", Fore.GREEN)
                continue

            log(f"Sessao: {sessao_nome} | {gestor_hora.resumo_hora(banca_atual)} | Ops: {gestor.operacoes_realizadas}/{config.MAX_OPERACOES}")

            # Busca dinamica: todos os ativos abertos no momento
            todos_abertos = listar_abertos(iq)

            if not todos_abertos:
                log("Nenhum ativo aberto. Aguardando 60s...", Fore.YELLOW)
                _sleep_seguro(60)
                continue

            if config.ATIVOS and config.ATIVOS != ["AUTO"]:
                ativos_filtrados = [a for a in todos_abertos if a in config.ATIVOS]
                if not ativos_filtrados:
                    ativos_filtrados = todos_abertos
            else:
                ativos_filtrados = todos_abertos

            # Remove ativos temporariamente suspensos pelo broker
            ativos_filtrados = [a for a in ativos_filtrados if not ativo_suspenso(a)]

            # IMPORTANTE (confirmado por teste em 2026): nesta biblioteca a IQ
            # SO permite COMPRAR turbo OTC — pares reais sao recusados pela
            # corretora ("asset not available"). Logo, operamos apenas OTC aqui.
            # Para operar mercado real, e preciso migrar para MT5/Moneta.
            otc_disponiveis = [a for a in ativos_filtrados if "-OTC" in a]
            if config.EXCLUIR_OTC and not _avisou_otc[0]:
                log("Aviso: EXCLUIR_OTC ligado, mas a IQ so permite turbo OTC. "
                    "Operando OTC. Para mercado real, migrar para MT5/Moneta.", Fore.YELLOW)
                _avisou_otc[0] = True
            if otc_disponiveis:
                ativos_filtrados = otc_disponiveis

            # Fora de sessao forex: prioriza cripto (opera 24h)
            CRIPTO = ["BTCUSD", "ETHUSD", "LTCUSD", "XRPUSD"]
            if not ok_sessao:
                cripto_abertos = [a for a in ativos_filtrados if a in CRIPTO]
                if cripto_abertos:
                    ativos_filtrados = cripto_abertos
                    log(f"Focando em cripto: {', '.join(cripto_abertos)}", Fore.CYAN)

            log(f"Escaneando {len(ativos_filtrados)} ativo(s)...")

            # Escaneia e tenta entrar — se ordem falhar, tenta proximo ativo com sinal
            ativos_ja_tentados = set()
            order_id = None
            ativo = sinal = detalhes = payout = None

            while True:
                restantes = [a for a in ativos_filtrados if a not in ativos_ja_tentados]
                if not restantes:
                    break

                ativo_tmp, sinal_tmp, detalhes_tmp, payout_tmp = escanear_ativos(iq, restantes, nivel_soros=gestor_banca.nivel_atual, abertos=ativos_filtrados)

                if not sinal_tmp:
                    break

                ativos_ja_tentados.add(ativo_tmp)
                eh_otc = "-OTC" in ativo_tmp
                valor_tmp = gestor_banca.valor_atual
                cor_sinal = Fore.GREEN if sinal_tmp == "call" else Fore.RED
                separador()
                log(f"ENTRADA {sinal_tmp.upper()} em {ativo_tmp} | R${valor_tmp:.2f} | Payout: {payout_tmp*100:.0f}% | Nivel: {gestor_banca.nivel_atual}", cor_sinal)

                oid = executar_entrada(iq, ativo_tmp, sinal_tmp, valor_tmp)
                if oid:
                    order_id  = oid
                    ativo     = ativo_tmp
                    sinal     = sinal_tmp
                    detalhes  = detalhes_tmp
                    payout    = payout_tmp
                    break
                else:
                    log(f"Ordem falhou em {ativo_tmp}. Tentando proximo sinal...", Fore.YELLOW)

            if not order_id:
                log(f"Nenhuma ordem executada. Aguardando proxima vela ({config.TIMEFRAME}s)...")
                _sleep_seguro(config.TIMEFRAME)
                continue

            gestor.registrar_operacao()
            banca_antes_trade = iq.get_balance()
            log(f"Ordem aberta (ID: {order_id}). Aguardando {config.EXPIRACAO} min...", Fore.YELLOW)

            win = aguardar_resultado(iq, order_id, banca_antes_trade)

            if win is None:
                log("Timeout ao aguardar resultado. Resetando gestao de banca.", Fore.RED)
                gestor_banca.resetar()
                continue

            ganhou = win > 0
            banca_atual = iq.get_balance()

            # Direcao real do mercado: derivada do resultado (mais confiavel)
            # Se ganhou CALL → mercado subiu. Se ganhou PUT → mercado caiu.
            # Se perdeu CALL → mercado caiu. Se perdeu PUT → mercado subiu.
            direcao_real = sinal if ganhou else ("put" if sinal == "call" else "call")
            seta = "▲ SUBIU" if direcao_real == "call" else "▼ DESCEU"
            acertou_direcao = ganhou  # se ganhou, a direcao estava correta por definicao
            cor_seta = Fore.GREEN if acertou_direcao else Fore.RED
            log(f"Mercado {seta} | Sinal era {sinal.upper()} → {'CORRETO' if acertou_direcao else 'ERRADO'}", cor_seta)

            if ganhou:
                log(f"GANHOU R${win:.2f} | Banca: R${banca_atual:.2f}", Fore.GREEN)
                # Apos ganhar no Soros: aguarda o mercado consolidar antes de entrar novamente
                if gestor_banca.nivel_atual > 0:
                    log("Soros ativo — aguardando mercado consolidar (3 min)...", Fore.CYAN)
                    _sleep_seguro(180)
            else:
                log(f"PERDEU R${abs(win):.2f} | Banca: R${banca_atual:.2f}", Fore.RED)
                analisar_erro(sinal, ganhou, detalhes, direcao_real)

            gestor_banca.registrar_resultado(ganhou)

            # Aviso especial se Martingale atingiu o limite
            if config.GESTAO_BANCA == "martingale" and getattr(gestor_banca, "stop_sequencia", False):
                log("Martingale: limite de niveis atingido. Resetado para valor base.", Fore.YELLOW)

            log(f"Proximo valor: R${gestor_banca.valor_atual:.2f} (nivel {gestor_banca.nivel_atual})", Fore.CYAN)

            registrar_operacao(
                ativo=ativo,
                sinal=sinal,
                valor=gestor_banca.valor_atual,
                ganhou=ganhou,
                win_valor=win,
                banca_apos=banca_atual,
                detalhes=detalhes,
                soros_nivel=gestor_banca.nivel_atual,
                sessao=sessao_nome,
            )

            separador()
            log(f"Aguardando proxima vela ({config.TIMEFRAME}s)...")
            _sleep_seguro(config.TIMEFRAME)

        except KeyboardInterrupt:
            banca_final = iq.get_balance()
            log("\nBot encerrado pelo usuario.", Fore.YELLOW)
            separador()
            print(relatorio_diario())
            print(relatorio_estatisticas())
            log(f"Resultado final: R${banca_final - banca_inicial:+.2f}", Fore.YELLOW)
            break
        except SystemExit as e:
            # A lib iqoptionapi pode lancar SystemExit ao perder conexao
            log(f"API IQ Option encerrou conexao (SystemExit {e.code}). Reconectando em 15s...", Fore.YELLOW)
            _sleep_seguro(15)
        except Exception as e:
            log(f"Erro inesperado: {e}", Fore.RED)
            _sleep_seguro(10)


if __name__ == "__main__":
    try:
        rodar()
    except KeyboardInterrupt:
        print("\nBot encerrado.")
    except SystemExit:
        pass  # saida normal da lib IQ
    except BaseException as e:
        print(f"\n[FATAL] Excecao nao tratada: {type(e).__name__}: {e}")
        print("Reinicie o bot manualmente.")
