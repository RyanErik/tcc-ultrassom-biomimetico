"""Analise offline de WAVs: mesmos criterios de morcego_auto.py.
Uso: python analise_dsp.py "C:\\caminho\\dos\\audios"
Dependencias: numpy scipy matplotlib
"""
import argparse
import csv
from pathlib import Path
import re
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt, hilbert, spectrogram
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

FREQ_MIN = 30000
FREQ_MAX = 80000
SUAVIZACAO_MS = 0.2
LIMIAR_DB = -18
DURACAO_MIN_MS = 0.5
INTERVALO_MERGE_MS = 1.0
PAUSA_ENTRE_REPETICOES = 1.0
EXEMPLO = 'XC1063016'
EXCLUIDOS = {'XC1162953', 'XC891462'}


def analisar(caminho):
    fs, audio = wavfile.read(caminho)
    if audio.ndim > 1:
        audio = audio[:, 0]
    audio = audio.astype(np.float32)
    if len(audio) == 0 or not np.all(np.isfinite(audio)):
        raise ValueError('Audio vazio ou com valores invalidos')
    maior = np.max(np.abs(audio))
    if maior == 0:
        raise ValueError('Audio sem sinal')
    audio /= maior
    freq_max = min(FREQ_MAX, fs * 0.45)
    if freq_max <= FREQ_MIN:
        raise ValueError('Taxa de amostragem insuficiente para o filtro')
    # Mesma sequencia e criterios do codigo original.
    sos = butter(6, [FREQ_MIN, freq_max], btype='bandpass', fs=fs, output='sos')
    filtrado = sosfilt(sos, audio)
    envelope = np.abs(hilbert(filtrado))
    janela = max(int(fs * SUAVIZACAO_MS / 1000), 1)
    if len(audio) < janela:
        raise ValueError('Audio menor que a janela de suavizacao')
    envelope = np.convolve(envelope, np.ones(janela) / janela, mode='same')
    envelope_db = 20 * np.log10(envelope + 1e-12)
    envelope_db -= np.max(envelope_db)
    mascara = envelope_db > LIMIAR_DB
    mudancas = np.diff(mascara.astype(np.int8))
    inicios = np.where(mudancas == 1)[0] + 1
    finais = np.where(mudancas == -1)[0] + 1
    if mascara[0]:
        inicios = np.insert(inicios, 0, 0)
    if mascara[-1]:
        finais = np.append(finais, len(mascara))
    chamados = []
    for inicio, fim in zip(inicios, finais):
        ti, tf = inicio / fs, fim / fs
        if tf - ti >= DURACAO_MIN_MS / 1000:
            chamados.append([ti, tf])
    eventos = []
    for ti, tf in chamados:
        if eventos and ti - eventos[-1][1] <= INTERVALO_MERGE_MS / 1000:
            eventos[-1][1] = tf
        else:
            eventos.append([ti, tf])
    eventos = np.asarray(eventos, dtype=float).reshape(-1, 2)
    return fs, audio, filtrado, envelope_db, eventos, len(inicios), len(chamados), freq_max


def estatisticas(x, prefixo):
    return {f'{prefixo}_min_ms': np.min(x) if len(x) else None,
            f'{prefixo}_media_ms': np.mean(x) if len(x) else None,
            f'{prefixo}_max_ms': np.max(x) if len(x) else None,
            f'{prefixo}_dp_ms': np.std(x, ddof=1) if len(x) > 1 else None}


def salvar_csv(caminho, linhas, campos):
    # Ponto e virgula e virgula decimal para Excel em portugues.
    def fmt(v):
        if v is None:
            return ''
        if isinstance(v, (float, np.floating)):
            return f'{v:.6f}'.replace('.', ',')
        return v
    with caminho.open('w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=campos, delimiter=';')
        w.writeheader()
        for linha in linhas:
            w.writerow({k: fmt(v) for k, v in linha.items()})


def graficos(out, id_audio, fs, audio, envelope_db, eventos, pico, pico_banda):
    t = np.arange(len(audio)) / fs
    # Espectrograma do audio original normalizado (nao filtrado).
    nperseg = min(1024, len(audio))
    f, ts, s = spectrogram(audio, fs=fs, window='hann', nperseg=nperseg,
                           noverlap=int(nperseg * 0.75), scaling='density', mode='psd')
    db = 10 * np.log10(np.maximum(s, 1e-30))
    db -= db.max()
    fig, ax = plt.subplots(figsize=(10, 4))
    im = ax.pcolormesh(ts, f / 1000, db, shading='auto', cmap='viridis', vmin=-70, vmax=0)
    ax.axhline(30, color='white', ls='--', lw=1, label='Limites do filtro')
    ax.axhline(min(80, fs * 0.45 / 1000), color='white', ls='--', lw=1)
    ax.axhline(40, color='red', ls=':', lw=1, label='Portadora de 40 kHz')
    ax.set(xlabel='Tempo (s)', ylabel='Frequencia (kHz)', ylim=(0, min(100, fs/2000)), xlim=(0,len(audio)/fs))
    ax.legend(loc='upper right', fontsize=8)
    fig.colorbar(im, ax=ax, label='PSD relativa (dB)')
    fig.tight_layout()
    fig.savefig(out / f'{id_audio}_espectrograma.png', dpi=300)
    plt.close(fig)

    # FFT global sem janela, como na analise espectral anterior.
    freq = np.fft.rfftfreq(len(audio), 1/fs)
    mag = np.abs(np.fft.rfft(audio))
    dbfft = 20 * np.log10(np.maximum(mag / max(mag.max(), 1e-30), 1e-12))
    fig, ax = plt.subplots(figsize=(10, 4))
    ax.plot(freq/1000, dbfft, lw=0.7)
    ax.axvline(pico/1000, ls='--', label=f'Pico (exceto DC): {pico/1000:.3f} kHz')
    if pico_banda is not None:
        ax.axvline(pico_banda/1000, color='tab:orange', ls=':', label=f'Pico na banda: {pico_banda/1000:.3f} kHz')
    ax.set(xlabel='Frequencia (kHz)', ylabel='Magnitude relativa (dB)', xlim=(0, fs/2000 if pico > 100000 else min(100, fs/2000)), ylim=(-100, 5))
    ax.legend()
    fig.tight_layout()
    fig.savefig(out / f'{id_audio}_espectro.png', dpi=300)
    plt.close(fig)

    fig, axes = plt.subplots(3, 1, figsize=(11, 7), sharex=True)
    axes[0].plot(t, audio, lw=0.5)
    axes[0].set_ylabel('Amplitude normalizada')
    axes[1].plot(t, envelope_db, lw=0.7)
    axes[1].axhline(LIMIAR_DB, ls='--', label='Limiar de -18 dB')
    axes[1].set_ylabel('Envoltoria (dB)')
    axes[1].legend(loc='lower right')
    for ti, tf in eventos:
        axes[1].axvspan(ti, tf, alpha=0.15, color='tab:green')
        axes[2].axvspan(ti, tf, color='tab:green')
    axes[2].set(ylim=(0,1), yticks=[], ylabel='Atividade\nprogramada', xlabel='Tempo (s)', xlim=(0,len(audio)/fs))
    fig.tight_layout()
    fig.savefig(out / f'{id_audio}_deteccao.png', dpi=300)
    plt.close(fig)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('pasta', nargs='?', default='.', help='Pasta contendo arquivos WAV')
    p.add_argument('--exemplo', default=EXEMPLO, help='Identificador do audio para os graficos')
    p.add_argument('--todos-graficos', action='store_true', help='Gerar graficos de todos os WAVs')
    args = p.parse_args()
    pasta = Path(args.pasta).expanduser().resolve()
    if not pasta.is_dir():
        p.error(f'Pasta inexistente: {pasta}')
    arquivos = sorted(a for a in pasta.iterdir() if a.is_file() and a.suffix.lower()=='.wav')
    arquivos = [a for a in arquivos if not any(x.upper() in EXCLUIDOS for x in re.findall(r'XC\d+', a.stem, re.I))]
    if not arquivos:
        p.error('Nenhum arquivo WAV encontrado na pasta')
    out = pasta / 'resultados_dsp_atualizado'
    out.mkdir(exist_ok=True)
    res, erros = [], []
    for caminho in arquivos:
        m = re.search(r'XC\d+', caminho.stem, re.I)
        id_audio = m.group(0).upper() if m else caminho.stem
        print(f'\nProcessando {caminho.name} ...')
        try:
            fs, audio, filtrado, env_db, ev, n_bruto, n_min, fmax = analisar(caminho)
            T = len(audio)/fs
            n = len(ev)
            dur = np.diff(ev, axis=1).ravel()*1000
            pausas = (ev[1:,0]-ev[:-1,1])*1000
            ipi = np.diff(ev[:,0])*1000
            ativo = dur.sum()/1000
            seq = ev[-1,1]-ev[0,0] if n else None
            fft = np.abs(np.fft.rfft(audio))
            pico = (np.argmax(fft[1:])+1)*fs/len(audio) if len(fft)>1 else None
            freq = np.fft.rfftfreq(len(audio), 1/fs)
            indices = np.flatnonzero((freq >= FREQ_MIN) & (freq <= fmax))
            pico_banda = freq[indices[np.argmax(fft[indices])]] if len(indices) else None
            linha = dict(gravacao=id_audio, arquivo=caminho.name, fs_Hz=fs, amostras=len(audio), duracao_s=T,
                        frequencia_dominante_kHz=pico/1000 if pico is not None else None,
                        frequencia_dominante_banda_kHz=pico_banda/1000 if pico_banda is not None else None,
                        limite_superior_filtro_kHz=fmax/1000, eventos_acima_limiar=n_bruto,
                        eventos_apos_duracao_minima=n_min, eventos_detectados=n,
                        **estatisticas(dur,'duracao'), **estatisticas(pausas,'pausa'),
                        **estatisticas(ipi,'intervalo_inicio_inicio'),
                        taxa_eventos_por_s=n/T, tempo_ativo_s=ativo,
                        atividade_gravacao_pct=100*ativo/T, duracao_sequencia_s=seq,
                        atividade_sequencia_pct=100*ativo/seq if seq else None,
                        atividade_repeticao_pct=100*ativo/(seq+PAUSA_ENTRE_REPETICOES) if seq else None)
            linhas = [dict(evento=i+1,inicio_s=ti,fim_s=tf,duracao_ms=dur[i],
                           pausa_ate_proximo_ms=pausas[i] if i<len(pausas) else None,
                           intervalo_inicio_inicio_ms=ipi[i] if i<len(ipi) else None)
                      for i,(ti,tf) in enumerate(ev)]
            salvar_csv(out / f'{caminho.stem}_eventos.csv', linhas,
                       ['evento','inicio_s','fim_s','duracao_ms','pausa_ate_proximo_ms','intervalo_inicio_inicio_ms'])
            res.append(linha)
            print(f'  {n} eventos | duracao {T:.3f} s | pico FFT {pico/1000:.3f} kHz' if pico is not None else f'  {n} eventos')
            if pico_banda is not None:
                print(f'  Pico na banda: {pico_banda/1000:.3f} kHz')
            print(f'  Atividade na gravacao: {100*ativo/T:.2f}%')
            if n:
                print(f'  Duracao media: {dur.mean():.3f} ms')
            if len(pausas):
                print(f'  Pausa media: {pausas.mean():.3f} ms')
            if args.todos_graficos or id_audio.upper()==args.exemplo.upper():
                try:
                    graficos(out, id_audio, fs, audio, env_db, ev, pico, pico_banda)
                except Exception as e:
                    erros.append(dict(arquivo=caminho.name, etapa='graficos', erro=str(e)))
                    print(f'  Erro nos graficos: {e}')
        except Exception as e:
            erros.append(dict(arquivo=caminho.name, etapa='analise', erro=str(e)))
            print(f'  Erro: {e}')
    if res:
        salvar_csv(out/'resumo_gravacoes.csv', res, list(res[0]))
    salvar_csv(out/'erros.csv', erros, ['arquivo','etapa','erro'])
    print(f'\nAnalisados: {len(res)}/{len(arquivos)}. Resultados em: {out}')
    print('As metricas temporais sao calculadas offline; nao sao medicoes do PWM fisico.')

if __name__=='__main__':
    main()
