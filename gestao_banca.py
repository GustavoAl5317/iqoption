class SorosManager:
    """
    Reinveste o lucro das operacoes ganhas por N niveis.
    Ao perder ou completar todos os niveis, volta ao valor base.
    """

    def __init__(self, valor_base: float, niveis: int = 2, payout: float = 0.82):
        self.valor_base = valor_base
        self.niveis = niveis
        self.payout = payout
        self._nivel = 0
        self._valor = valor_base

    @property
    def valor_atual(self) -> float:
        return round(self._valor, 2)

    @property
    def nivel_atual(self) -> int:
        return self._nivel

    def registrar_resultado(self, ganhou: bool) -> float:
        if ganhou and self._nivel < self.niveis:
            lucro = self._valor * self.payout
            self._valor = self._valor + lucro
            self._nivel += 1
        else:
            self._nivel = 0
            self._valor = self.valor_base
        return self.valor_atual

    def resetar(self):
        self._nivel = 0
        self._valor = self.valor_base


class MartingaleManager:
    """
    Dobra o valor apos cada perda ate atingir o limite de niveis.
    Ao ganhar ou atingir o limite, volta ao valor base.

    ATENCAO: Use com cautela. 5 perdas seguidas podem zerar a banca.
    Recomendado: maximo 3 niveis.
    """

    def __init__(self, valor_base: float, max_niveis: int = 3, multiplicador: float = 2.2):
        self.valor_base = valor_base
        self.max_niveis = max_niveis
        self.multiplicador = multiplicador
        self._nivel = 0
        self._valor = valor_base
        self.stop_sequencia = False

    @property
    def valor_atual(self) -> float:
        return round(self._valor, 2)

    @property
    def nivel_atual(self) -> int:
        return self._nivel

    def registrar_resultado(self, ganhou: bool) -> float:
        if ganhou:
            # Ganhou: reseta para o valor base
            self._nivel = 0
            self._valor = self.valor_base
            self.stop_sequencia = False
        else:
            if self._nivel >= self.max_niveis:
                # Atingiu o limite de niveis: para a sequencia e reseta
                self._nivel = 0
                self._valor = self.valor_base
                self.stop_sequencia = True
            else:
                # Dobra (com multiplicador) para recuperar a perda + ter lucro
                self._nivel += 1
                self._valor = round(self._valor * self.multiplicador, 2)
                self.stop_sequencia = False
        return self.valor_atual

    def resetar(self):
        self._nivel = 0
        self._valor = self.valor_base
        self.stop_sequencia = False


class GestorHorario:
    """
    Controla meta e stop loss por hora.
    - Meta: R$50 de lucro na hora → para e espera proxima hora
    - Stop: 20% da banca no inicio da hora → para e espera proxima hora
    """

    def __init__(self, meta_hora: float = 50.0, stop_pct_hora: float = 0.20):
        self.meta_hora = meta_hora
        self.stop_pct_hora = stop_pct_hora
        self._banca_inicio_hora = None
        self._hora_atual = None
        self._motivo_pausa = None

    def nova_hora(self, banca_atual: float, hora: int):
        self._banca_inicio_hora = banca_atual
        self._hora_atual = hora
        self._motivo_pausa = None

    def verificar(self, banca_atual: float, hora: int) -> tuple[bool, str | None]:
        """Retorna (pode_operar, motivo_pausa)"""
        # Nova hora — reseta
        if hora != self._hora_atual:
            self.nova_hora(banca_atual, hora)
            return True, None

        if self._banca_inicio_hora is None:
            self.nova_hora(banca_atual, hora)
            return True, None

        lucro_hora = banca_atual - self._banca_inicio_hora
        stop_valor = self._banca_inicio_hora * self.stop_pct_hora

        if lucro_hora >= self.meta_hora:
            self._motivo_pausa = f"Meta de R${self.meta_hora:.0f}/hora atingida! Lucro: R${lucro_hora:.2f}"
            return False, self._motivo_pausa

        if lucro_hora <= -stop_valor:
            self._motivo_pausa = f"Stop da hora atingido (perda: R${abs(lucro_hora):.2f})"
            return False, self._motivo_pausa

        return True, None

    def resumo_hora(self, banca_atual: float) -> str:
        if self._banca_inicio_hora is None:
            return ""
        lucro = banca_atual - self._banca_inicio_hora
        falta = self.meta_hora - lucro
        return f"Hora: R${lucro:+.2f} | Falta R${falta:.2f} p/ meta"


class GestorRisco:
    """Controla stop loss diario, stop gain e limite de operacoes."""

    def __init__(
        self,
        banca_inicial: float,
        stop_loss_pct: float = 0.10,
        stop_gain_pct: float = 0.20,
        max_operacoes: int = 10,
    ):
        self.banca_inicial = banca_inicial
        self.limite_perda = banca_inicial * stop_loss_pct
        self.limite_ganho = banca_inicial * stop_gain_pct
        self.max_operacoes = max_operacoes
        self._operacoes = 0
        self._motivo_parada = None

    @property
    def operacoes_realizadas(self) -> int:
        return self._operacoes

    @property
    def motivo_parada(self) -> str | None:
        return self._motivo_parada

    def pode_operar(self, banca_atual: float) -> bool:
        resultado_dia = banca_atual - self.banca_inicial

        if resultado_dia <= -self.limite_perda:
            self._motivo_parada = f"Stop Loss atingido (perda: R${abs(resultado_dia):.2f})"
            return False

        if resultado_dia >= self.limite_ganho:
            self._motivo_parada = f"Stop Gain atingido (lucro: R${resultado_dia:.2f})"
            return False

        if self._operacoes >= self.max_operacoes:
            self._motivo_parada = f"Limite de {self.max_operacoes} operacoes atingido"
            return False

        return True

    def registrar_operacao(self):
        self._operacoes += 1
