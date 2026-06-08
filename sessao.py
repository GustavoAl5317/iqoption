from datetime import datetime, timezone, time as dtime


# Sessoes reais do mercado forex (UTC)
SESSOES = {
    "Asia":           (dtime(0, 0),  dtime(9, 0)),   # 21h-06h BRT
    "Londres":        (dtime(7, 0),  dtime(16, 0)),  # 04h-13h BRT
    "Nova York":      (dtime(12, 0), dtime(21, 0)),  # 09h-18h BRT
    "Overlap LDN/NY": (dtime(13, 0), dtime(17, 0)),  # 10h-14h BRT (melhor)
}

# Unico horario ruim real: fechamento diario das 21h-22h UTC (18h-19h BRT)
# e fim de semana
FECHAMENTO_DIARIO_INICIO = dtime(21, 0)
FECHAMENTO_DIARIO_FIM    = dtime(22, 0)

# Melhores pares por sessao
PARES_SESSAO = {
    "Asia":           ["USDJPY", "AUDUSD", "NZDUSD", "AUDJPY", "CADJPY"],
    "Londres":        ["EURUSD", "GBPUSD", "EURGBP", "EURJPY", "GBPJPY"],
    "Nova York":      ["EURUSD", "GBPUSD", "USDCAD", "USDCHF", "USDJPY"],
    "Overlap LDN/NY": ["EURUSD", "GBPUSD", "EURUSD", "GBPJPY", "USDCAD"],
}


def hora_utc_agora() -> dtime:
    return datetime.now(timezone.utc).time()


def sessao_ativa() -> str | None:
    agora = hora_utc_agora()
    # Overlap primeiro (mais especifico)
    for nome in ["Overlap LDN/NY", "Nova York", "Londres", "Asia"]:
        inicio, fim = SESSOES[nome]
        if inicio <= agora <= fim:
            return nome
    return None


def horario_fechamento() -> bool:
    """Fechamento diario 21h-22h UTC — unico horario realmente ruim."""
    agora = hora_utc_agora()
    return FECHAMENTO_DIARIO_INICIO <= agora <= FECHAMENTO_DIARIO_FIM


def is_fim_de_semana() -> bool:
    dia = datetime.now(timezone.utc).weekday()
    return dia >= 5


def pares_recomendados_agora() -> list[str]:
    """Retorna pares mais adequados para a sessao atual."""
    sessao = sessao_ativa()
    if sessao:
        return PARES_SESSAO.get(sessao, [])
    return []


def ativo_recomendado(ativos: list[str]) -> list[str]:
    if is_fim_de_semana():
        otc = [a for a in ativos if "OTC" in a]
        return otc if otc else ativos
    else:
        return ativos


def pode_operar(filtro_ativo: bool = True) -> tuple[bool, str]:
    if not filtro_ativo:
        return True, "filtro desativado"

    if is_fim_de_semana():
        return False, "Fim de semana — apenas OTC disponivel"

    if horario_fechamento():
        return False, "Fechamento diario (21h-22h UTC = 18h-19h BRT)"

    sessao = sessao_ativa()
    if sessao:
        return True, sessao

    return True, "Mercado aberto"
