import argparse
import time
import numpy as np

from pathlib import Path
from scipy.io import wavfile
from scipy.signal import butter, sosfilt, hilbert


# ==================================================
# PARAMETROS DO SISTEMA
# ==================================================

PWM_CHIP = Path("/sys/class/pwm/pwmchip0")
PWM_PATH = PWM_CHIP / "pwm0"

FREQ_PWM = 40000
DUTY_CYCLE = 0.5

PERIODO_NS = int(1e9 / FREQ_PWM)
DUTY_NS = int(PERIODO_NS * DUTY_CYCLE)

FREQ_MIN = 30000
FREQ_MAX = 80000
ORDEM_FILTRO = 6

SUAVIZACAO_MS = 0.2
LIMIAR_DB = -18
DURACAO_MIN_MS = 0.5
INTERVALO_MERGE_MS = 1.0

PAUSA_REPETICAO = 1.0


# ==================================================
# CONTROLE DO PWM POR HARDWARE
# ==================================================

def escrever(caminho, valor):
    caminho.write_text(str(valor))


def configurar_pwm():

    if not PWM_PATH.exists():
        escrever(PWM_CHIP / "export", 0)
        time.sleep(0.2)

    escrever(PWM_PATH / "enable", 0)
    escrever(PWM_PATH / "duty_cycle", 0)
    escrever(PWM_PATH / "period", PERIODO_NS)
    escrever(PWM_PATH / "duty_cycle", DUTY_NS)


def ativar_pwm():
    escrever(PWM_PATH / "enable", 1)


def desativar_pwm():
    escrever(PWM_PATH / "enable", 0)


# ==================================================
# LEITURA E NORMALIZACAO
# ==================================================

def carregar_audio(caminho):

    fs, audio = wavfile.read(caminho)

    if audio.ndim > 1:
        audio = audio[:, 0]

    audio = audio.astype(np.float32)

    if audio.size == 0:
        raise ValueError("Arquivo WAV vazio.")

    if not np.all(np.isfinite(audio)):
        raise ValueError("Amostras invalidas.")

    amplitude_maxima = np.max(np.abs(audio))

    if amplitude_maxima == 0:
        raise ValueError("Audio sem sinal.")

    audio /= amplitude_maxima

    return fs, audio


# ==================================================
# FILTRAGEM PASSA-BANDA
# ==================================================

def filtrar_audio(audio, fs):

    freq_superior = min(FREQ_MAX, fs * 0.45)

    if freq_superior <= FREQ_MIN:
        raise ValueError(
            "Taxa de amostragem insuficiente."
        )

    sos = butter(
        ORDEM_FILTRO,
        [FREQ_MIN, freq_superior],
        btype="bandpass",
        fs=fs,
        output="sos"
    )

    return sosfilt(sos, audio)


# ==================================================
# EXTRACAO E SUAVIZACAO DA ENVOLTORIA
# ==================================================

def calcular_envoltoria(audio_filtrado, fs):

    envoltoria = np.abs(hilbert(audio_filtrado))

    janela = max(
        int(fs * SUAVIZACAO_MS / 1000), 1
    )

    if len(envoltoria) < janela:
        raise ValueError("Gravacao muito curta.")

    kernel = np.ones(janela) / janela

    envoltoria = np.convolve(
        envoltoria,
        kernel,
        mode="same"
    )

    envoltoria_db = 20 * np.log10(
        envoltoria + 1e-12
    )

    envoltoria_db -= np.max(envoltoria_db)

    return envoltoria_db


# ==================================================
# DETECCAO DOS INTERVALOS TEMPORAIS
# ==================================================

def detectar_eventos(envoltoria_db, fs):

    mascara = envoltoria_db > LIMIAR_DB

    mudancas = np.diff(
        mascara.astype(np.int8)
    )

    inicios = np.where(mudancas == 1)[0] + 1
    finais = np.where(mudancas == -1)[0] + 1

    if mascara[0]:
        inicios = np.insert(inicios, 0, 0)

    if mascara[-1]:
        finais = np.append(
            finais, len(mascara)
        )

    eventos_brutos = len(inicios)

    # Selecao pela duracao minima
    duracao_minima = DURACAO_MIN_MS / 1000
    eventos = []

    for inicio, fim in zip(inicios, finais):

        t_inicio = inicio / fs
        t_fim = fim / fs

        if t_fim - t_inicio >= duracao_minima:
                eventos.append([t_inicio, t_fim])

    eventos_selecionados = len(eventos)

    # Uniao dos eventos proximos
    intervalo_maximo = INTERVALO_MERGE_MS / 1000

    eventos_finais = []

    for inicio, fim in eventos:

        if (
                eventos_finais
                and inicio - eventos_finais[-1][1]
                <= intervalo_maximo
        ):
                eventos_finais[-1][1] = fim

        else:
                eventos_finais.append([inicio, fim])

    print("Eventos acima do limiar:",
            eventos_brutos)

    print("Eventos apos duracao minima:",
            eventos_selecionados)

    print("Eventos finais:",
            len(eventos_finais))

    return eventos_finais


# ==================================================
# PROCESSAMENTO COMPLETO
# ==================================================

def processar_gravacao(caminho):

    fs, audio = carregar_audio(caminho)

    audio_filtrado = filtrar_audio(audio, fs)

    envoltoria_db = calcular_envoltoria(
        audio_filtrado, fs
    )

    eventos = detectar_eventos(
        envoltoria_db, fs
    )

    duracao_gravacao = len(audio) / fs

    return eventos, duracao_gravacao


# ==================================================
# CARACTERIZACAO TEMPORAL
# ==================================================

def caracterizar_eventos(eventos, duracao_gravacao):

    eventos = np.asarray(eventos, dtype=float)

    duracoes = eventos[:, 1] - eventos[:, 0]

    pausas = (
        eventos[1:, 0] - eventos[:-1, 1]
    )

    tempo_ativo = np.sum(duracoes)

    duracao_sequencia = (
        eventos[-1, 1] - eventos[0, 0]
    )

    taxa_eventos = len(eventos) / duracao_gravacao

    atividade_gravacao = (
        100 * tempo_ativo / duracao_gravacao
    )

    atividade_sequencia = (
        100 * tempo_ativo / duracao_sequencia
    )

    atividade_repeticao = (
        100 * tempo_ativo /
        (duracao_sequencia + PAUSA_REPETICAO)
    )

    print("\nCaracterizacao temporal")

    print(f"Eventos: {len(eventos)}")

    print(
        f"Duracao media: "
        f"{np.mean(duracoes) * 1000:.3f} ms"
    )

    if len(pausas) > 0:
        print(
            f"Pausa media: "
            f"{np.mean(pausas) * 1000:.3f} ms"
        )

    print(f"Taxa de eventos: {taxa_eventos:.2f}/s")

    print(f"Tempo ativo: {tempo_ativo:.6f} s")

    print(
        f"Duracao da sequencia: "
        f"{duracao_sequencia:.6f} s"
    )

    print(
        f"Atividade na gravacao: "
        f"{atividade_gravacao:.2f}%"
    )

    print(
        f"Atividade na sequencia: "
        f"{atividade_sequencia:.2f}%"
    )

    print(
        f"Atividade na repeticao: "
        f"{atividade_repeticao:.2f}%"
    )


# ==================================================
# TEMPORIZACAO DOS EVENTOS
# ==================================================

def aguardar_instante(alvo):

    while True:

        restante = alvo - time.monotonic()

        if restante <= 0:
            return

        if restante > 0.002:
            time.sleep(restante - 0.001)


# ==================================================
# REPRODUCAO DOS PADROES TEMPORAIS
# ==================================================

def reproduzir_eventos(eventos):

    primeiro_evento = eventos[0][0]

    referencia = time.monotonic()

    for inicio, fim in eventos:

        instante_inicio = (
            referencia + inicio - primeiro_evento
        )

        instante_fim = (
            referencia + fim - primeiro_evento
        )

        # Aguarda o inicio programado
        aguardar_instante(instante_inicio)

        # Ignora eventos cujo termino ja passou
        if time.monotonic() >= instante_fim:
            continue

        # Ativa o PWM de 40 kHz
        ativar_pwm()

        # Aguarda o termino programado
        aguardar_instante(instante_fim)

        # Desativa o PWM
        desativar_pwm()


# ==================================================
# PROGRAMA PRINCIPAL
# ==================================================

def main():

    parser = argparse.ArgumentParser(
        description="Controle temporal do PWM"
    )

    parser.add_argument(
        "arquivo",
        type=Path,
        help="Caminho da gravacao WAV"
    )

    args = parser.parse_args()

    # Processa a gravacao uma unica vez
    eventos, duracao = processar_gravacao(
        args.arquivo
    )

    if not eventos:
        raise RuntimeError(
                "Nenhum evento foi detectado."
        )

    caracterizar_eventos(eventos, duracao)

    try:

        configurar_pwm()

        print("\nReproducao iniciada.")
        print("Pressione CTRL+C para encerrar.")

        while True:

                reproduzir_eventos(eventos)

                desativar_pwm()

                time.sleep(PAUSA_REPETICAO)

    except KeyboardInterrupt:

        print("\nReproducao interrompida.")

    finally:

        if PWM_PATH.exists():
            desativar_pwm()


if __name__ == "__main__":
    main()
