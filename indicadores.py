import pandas as pd
import pandas_ta as ta
from typing import Literal

Sinal = Literal["call", "put"] | None


def _df(candles: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(candles)
    # iqoptionapi retorna 'max'/'min' — renomeia para 'high'/'low'
    if "max" in df.columns and "high" not in df.columns:
        df.rename(columns={"max": "high", "min": "low"}, inplace=True)
    for col in ("open", "close", "high", "low"):
        df[col] = df[col].astype(float)
    return df


def sinal_rsi(candles: list[dict], periodo: int = 14, oversold: float = 30, overbought: float = 70) -> Sinal:
    df = _df(candles)
    rsi = ta.rsi(df["close"], length=periodo)
    valor = rsi.iloc[-1]
    if pd.isna(valor):
        return None
    if valor < oversold:
        return "call"
    if valor > overbought:
        return "put"
    return None


def sinal_bollinger(candles: list[dict], periodo: int = 20, std: float = 2.0) -> Sinal:
    df = _df(candles)
    bb = ta.bbands(df["close"], length=periodo, std=std)
    if bb is None or bb.empty:
        return None

    # Encontra colunas dinamicamente (pandas_ta pode variar o nome)
    cols_lower = [c for c in bb.columns if c.startswith("BBL_")]
    cols_upper = [c for c in bb.columns if c.startswith("BBU_")]
    if not cols_lower or not cols_upper:
        return None

    close = df["close"].iloc[-1]
    lower = bb[cols_lower[0]].iloc[-1]
    upper = bb[cols_upper[0]].iloc[-1]

    if pd.isna(lower) or pd.isna(upper):
        return None

    if close <= lower:
        return "call"
    if close >= upper:
        return "put"
    return None


def sinal_macd(candles: list[dict], fast: int = 12, slow: int = 26, signal: int = 9) -> Sinal:
    df = _df(candles)
    macd = ta.macd(df["close"], fast=fast, slow=slow, signal=signal)
    if macd is None or macd.empty:
        return None

    cols_macd = [c for c in macd.columns if c.startswith("MACD_") and not c.startswith("MACDs_") and not c.startswith("MACDh_")]
    cols_sig  = [c for c in macd.columns if c.startswith("MACDs_")]
    if not cols_macd or not cols_sig:
        return None

    macd_line = macd[cols_macd[0]]
    sig_line  = macd[cols_sig[0]]

    if len(macd_line) < 1:
        return None

    # Histograma = distancia entre a linha MACD e a linha de sinal (forca do momentum)
    hist = (macd_line - sig_line).dropna()
    if hist.empty:
        return None

    atual = hist.iloc[-1]
    # Forca tipica recente — so vota quando o momentum supera o normal dos ultimos 20
    ref = hist.abs().tail(20).mean()
    if pd.isna(atual) or pd.isna(ref) or ref == 0:
        return None

    if atual > ref:
        return "call"
    if atual < -ref:
        return "put"
    return None


def valor_adx(candles: list[dict], periodo: int = 14) -> float | None:
    df = _df(candles)
    adx = ta.adx(df["high"], df["low"], df["close"], length=periodo)
    if adx is None or adx.empty:
        return None
    cols = [c for c in adx.columns if c.startswith("ADX_")]
    if not cols:
        return None
    val = adx[cols[0]].iloc[-1]
    return None if pd.isna(val) else float(val)


def adx_subindo(candles: list[dict], periodo: int = 14, lookback: int = 3) -> bool:
    """
    Retorna True se o ADX esta subindo (tendencia se fortalecendo).
    Compara a media das ultimas 'lookback' velas com o valor atual.
    Um ADX caindo perto do threshold de tendencia forte e sinal de tendencia morrendo.
    """
    df = _df(candles)
    adx = ta.adx(df["high"], df["low"], df["close"], length=periodo)
    if adx is None or adx.empty:
        return True  # sem dados: nao bloqueia
    cols = [c for c in adx.columns if c.startswith("ADX_")]
    if not cols:
        return True
    serie = adx[cols[0]].dropna()
    if len(serie) < lookback + 1:
        return True
    atual   = float(serie.iloc[-1])
    anterior = float(serie.iloc[-(lookback + 1)])
    return atual >= anterior  # True se ADX nao caiu


def direcao_tendencia(candles: list[dict], periodo: int = 14) -> Sinal:
    """
    Detecta direcao real da tendencia combinando:
    - +DI/-DI do ADX (tendencia tecnica)
    - Direcao das ultimas 3 velas (movimento recente do preco)
    Se os dois concordam = sinal forte de direcao.
    Se divergem = retorna direcao das velas (mais recente e confiavel).
    """
    df = _df(candles)

    # Direcao das ultimas 5 velas (preco real recente)
    if len(df) >= 5:
        closes = df["close"].iloc[-5:].values
        subiu  = sum(1 for i in range(1, len(closes)) if closes[i] > closes[i-1])
        desceu = sum(1 for i in range(1, len(closes)) if closes[i] < closes[i-1])
        if subiu > desceu:
            direcao_velas = "call"
        elif desceu > subiu:
            direcao_velas = "put"
        else:
            direcao_velas = None
    else:
        direcao_velas = None

    # +DI/-DI do ADX
    adx = ta.adx(df["high"], df["low"], df["close"], length=periodo)
    direcao_adx = None
    if adx is not None and not adx.empty:
        cols_dmp = [c for c in adx.columns if c.startswith("DMP_")]
        cols_dmn = [c for c in adx.columns if c.startswith("DMN_")]
        if cols_dmp and cols_dmn:
            dmp = adx[cols_dmp[0]].iloc[-1]
            dmn = adx[cols_dmn[0]].iloc[-1]
            if not pd.isna(dmp) and not pd.isna(dmn):
                direcao_adx = "call" if dmp > dmn else "put"

    # Prioriza velas recentes — mais confiavel que ADX para direcao imediata
    return direcao_velas or direcao_adx


def regime_mercado(candles: list[dict], adx_threshold: float = 25) -> str:
    """
    Retorna 'tendencia' ou 'lateral' com base no ADX.
    """
    adx = valor_adx(candles)
    if adx is None:
        return "indefinido"
    return "tendencia" if adx >= adx_threshold else "lateral"


def sinal_fibonacci(candles: list[dict], janela: int = 50) -> Sinal:
    """
    Retracao de Fibonacci.
    Pega o topo e o fundo dos ultimos 'janela' candles e mede a 'zona dourada'
    de retracao (entre 38,2% e 61,8%):
    - Tendencia de alta (fundo antes do topo): se o preco recuou para a zona,
      espera-se que quique para cima -> 'call'
    - Tendencia de baixa (topo antes do fundo): se o preco subiu ate a zona,
      espera-se continuacao da queda -> 'put'
    """
    df = _df(candles)
    if len(df) < janela:
        janela = len(df)
    if janela < 5:
        return None

    trecho = df.iloc[-janela:]
    idx_topo  = trecho["high"].idxmax()
    idx_fundo = trecho["low"].idxmin()
    topo  = float(trecho["high"].loc[idx_topo])
    fundo = float(trecho["low"].loc[idx_fundo])

    amplitude = topo - fundo
    if amplitude <= 0:
        return None

    preco = float(df["close"].iloc[-1])

    if idx_fundo < idx_topo:
        # Tendencia de alta — zona de retracao entre 38,2% e 61,8% abaixo do topo
        zona_alta  = topo - 0.382 * amplitude
        zona_baixa = topo - 0.618 * amplitude
        if zona_baixa <= preco <= zona_alta:
            return "call"
    else:
        # Tendencia de baixa — zona de retracao entre 38,2% e 61,8% acima do fundo
        zona_baixa = fundo + 0.382 * amplitude
        zona_alta  = fundo + 0.618 * amplitude
        if zona_baixa <= preco <= zona_alta:
            return "put"

    return None
