from typing import Literal

Sinal = Literal["call", "put"] | None


def _corpo(vela: dict) -> float:
    return abs(float(vela["close"]) - float(vela["open"]))


def _amplitude(vela: dict) -> float:
    return _high(vela) - _low(vela)


def _low(vela: dict) -> float:
    return float(vela.get("low", vela.get("min", 0)))


def _high(vela: dict) -> float:
    return float(vela.get("high", vela.get("max", 0)))


def _sombra_inferior(vela: dict) -> float:
    return min(float(vela["open"]), float(vela["close"])) - _low(vela)


def _sombra_superior(vela: dict) -> float:
    return _high(vela) - max(float(vela["open"]), float(vela["close"]))


def detectar_pin_bar(vela: dict, proporcao: float = 2.0) -> Sinal:
    """
    Hammer  (bullish): sombra inferior >= proporcao * corpo → CALL
    Shooting Star (bearish): sombra superior >= proporcao * corpo → PUT
    """
    corpo = _corpo(vela)
    if corpo == 0:
        return None

    sombra_inf = _sombra_inferior(vela)
    sombra_sup = _sombra_superior(vela)

    if sombra_inf >= corpo * proporcao and sombra_sup < corpo * 0.5:
        return "call"
    if sombra_sup >= corpo * proporcao and sombra_inf < corpo * 0.5:
        return "put"
    return None


def detectar_engulfing(vela_anterior: dict, vela_atual: dict) -> Sinal:
    """
    Bullish Engulfing: vela atual verde engolfa a vermelha anterior → CALL
    Bearish Engulfing: vela atual vermelha engolfa a verde anterior → PUT
    """
    ant_alta = float(vela_anterior["close"]) > float(vela_anterior["open"])
    atual_alta = float(vela_atual["close"]) > float(vela_atual["open"])

    if (
        not ant_alta
        and atual_alta
        and float(vela_atual["open"]) <= float(vela_anterior["close"])
        and float(vela_atual["close"]) >= float(vela_anterior["open"])
    ):
        return "call"

    if (
        ant_alta
        and not atual_alta
        and float(vela_atual["open"]) >= float(vela_anterior["close"])
        and float(vela_atual["close"]) <= float(vela_anterior["open"])
    ):
        return "put"

    return None


def detectar_doji(vela: dict, tolerancia: float = 0.1) -> bool:
    amp = _amplitude(vela)
    if amp == 0:
        return False
    return (_corpo(vela) / amp) <= tolerancia


def sinal_padrao(candles: list[dict]) -> Sinal:
    """
    Verifica Pin Bar e Engulfing na ultima vela.
    Retorna o sinal encontrado ou None.
    """
    if len(candles) < 2:
        return None

    ultima = candles[-1]
    penultima = candles[-2]

    pin = detectar_pin_bar(ultima)
    if pin:
        return pin

    engulf = detectar_engulfing(penultima, ultima)
    if engulf:
        return engulf

    return None
