from typing import Literal
import config
from indicadores import sinal_rsi, sinal_bollinger, sinal_macd, valor_adx, regime_mercado, direcao_tendencia, sinal_fibonacci, adx_subindo
from padroes import sinal_padrao

Sinal = Literal["call", "put"] | None


def analisar(candles: list[dict], nivel_soros: int = 0) -> tuple[Sinal, dict]:
    """
    Analise profissional completa:
    1. Triple Confluencia: RSI + Bollinger + MACD (minimo 2 de 3)
    2. Filtro ADX: identifica regime de mercado
    3. Confirmacao por padrao de vela (opcional)

    Retorna (sinal, detalhes) onde detalhes tem todos os valores para o log.
    """
    rsi    = sinal_rsi(candles, config.RSI_PERIODO, config.RSI_OVERSOLD, config.RSI_OVERBOUGHT)
    bb     = sinal_bollinger(candles, config.BB_PERIODO, config.BB_STD)
    macd   = sinal_macd(candles, config.MACD_FAST, config.MACD_SLOW, config.MACD_SIGNAL)
    adx    = valor_adx(candles, config.ADX_PERIODO)
    regime = regime_mercado(candles, config.ADX_MINIMO)
    vela   = sinal_padrao(candles)
    fibo   = sinal_fibonacci(candles)
    direcao = direcao_tendencia(candles, config.ADX_PERIODO)
    adx_crescendo = adx_subindo(candles, config.ADX_PERIODO)

    detalhes = {
        "rsi": rsi,
        "bollinger": bb,
        "macd": macd,
        "adx": round(adx, 1) if adx else None,
        "adx_subindo": adx_crescendo,
        "regime": regime,
        "padrao_vela": vela,
        "fibonacci": fibo,
        "direcao_tendencia": direcao,
    }

    # Conta sinais — indicadores + padrao de vela + fibonacci contam como 1 cada
    sinais = [rsi, bb, macd, vela, fibo]
    calls = sinais.count("call")
    puts  = sinais.count("put")

    adx_valor = adx or 0

    # ADX muito baixo = mercado sem direcao, indicadores pouco confiaveis = nao entra
    if adx_valor < config.ADX_ENTRADA_MIN:
        detalhes["bloqueio"] = f"ADX baixo ({adx_valor:.1f}) — mercado sem direcao"
        return None, detalhes

    # MODO SEGUIR TENDENCIA (ADX alto): em tendencia forte os indicadores de
    # reversao (RSI/BB/Fib) ficam mudos, entao basta o MACD (momentum) confirmar
    # a direcao da tendencia para entrar a favor dela. E a faixa lucrativa (~57%).
    # Exige tambem que o ADX esteja subindo — ADX caindo = tendencia enfraquecendo.
    if adx_valor >= config.ADX_TENDENCIA_FORTE and direcao in ("call", "put") and macd == direcao:
        if not adx_crescendo:
            detalhes["bloqueio"] = f"ADX caindo ({adx_valor:.1f}) — tendencia perdendo forca"
            return None, detalhes
        opostos = puts if direcao == "call" else calls
        if opostos == 0:  # nenhum sinal contra a tendencia
            detalhes["minimo_sinais"] = "tendencia(MACD)"
            detalhes["modo"] = "seguir tendencia"
            return direcao, detalhes

    # MODO CONFLUENCIA: exige indicadores concordando.
    # ADX >= ADX_TENDENCIA_FORTE (33): minimo 2 sinais
    # ADX < 33: minimo 3 sinais — exige mais confirmacoes em mercados mais fracos
    if adx_valor >= config.ADX_TENDENCIA_FORTE:
        minimo = 2
    else:
        minimo = 3

    detalhes["minimo_sinais"] = minimo

    # Sinais conflitantes = nao entra
    if calls > 0 and puts > 0:
        return None, detalhes

    # Filtro de direcao: so bloqueia quando ADX_FILTRO_DIRECAO esta ativo (28).
    # Com ADX muito alto (>= 40) e 2+ indicadores concordando, confia nos indicadores
    # sobre as 5 velas recentes (ruido do M1 em tendencias fortes).
    ADX_IGNORAR_DIRECAO_VELAS = 40.0

    if calls >= minimo:
        usar_filtro_direcao = (
            adx_valor >= config.ADX_FILTRO_DIRECAO
            and adx_valor < ADX_IGNORAR_DIRECAO_VELAS
        )
        if usar_filtro_direcao and direcao == "put":
            detalhes["bloqueio"] = "tendencia de baixa — ignorando CALL"
            return None, detalhes
        if config.CONFIRMAR_VELA and vela != "call":
            detalhes["bloqueio"] = "sem confirmacao de vela para CALL"
            return None, detalhes
        return "call", detalhes

    if puts >= minimo:
        usar_filtro_direcao = (
            adx_valor >= config.ADX_FILTRO_DIRECAO
            and adx_valor < ADX_IGNORAR_DIRECAO_VELAS
        )
        if usar_filtro_direcao and direcao == "call":
            detalhes["bloqueio"] = "tendencia de alta — ignorando PUT"
            return None, detalhes
        if config.CONFIRMAR_VELA and vela != "put":
            detalhes["bloqueio"] = "sem confirmacao de vela para PUT"
            return None, detalhes
        return "put", detalhes

    return None, detalhes
