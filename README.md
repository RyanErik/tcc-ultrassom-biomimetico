# Sistema embarcado para geração de sinais elétricos de frequência ultrassônica

Repositório de códigos e resultados do Trabalho de Conclusão de Curso de Engenharia de Computação da Universidade Federal do Ceará (UFC), 2026.

## Objetivo

Desenvolver e avaliar tecnicamente um sistema embarcado baseado em Raspberry Pi para gerar sinais elétricos de frequência ultrassônica, utilizando padrões temporais extraídos de gravações de ecolocalização de morcegos, como base para futuras aplicações no controle comportamental de *Spodoptera frugiperda*.

## Funcionamento

As gravações WAV são normalizadas e processadas por um filtro Butterworth passa-banda, seguido da extração da envoltória pela transformada de Hilbert, suavização e detecção de eventos por limiar. Os intervalos identificados controlam a ativação e a desativação de uma portadora PWM de 40 kHz com ciclo de trabalho de 50%. O sistema utiliza os padrões temporais das gravações, sem reproduzir suas frequências e amplitudes originais.

| Parâmetro | Valor |
|---|---|
| Ordem configurada do filtro | 6 |
| Banda nominal | 30–80 kHz |
| Suavização | 0,2 ms |
| Limiar relativo | −18 dB |
| Duração mínima | 0,5 ms |
| Intervalo máximo para união | 1 ms |
| Frequência PWM | 40 kHz |
| Ciclo de trabalho da portadora | 50% |

O limite superior efetivo do filtro é o menor valor entre 80 kHz e 45% da taxa de amostragem.

## Componentes

- Raspberry Pi com PWM por hardware na GPIO18;
- Módulo amplificador TDA2030A;
- Transdutor piezoelétrico;
- Baterias 18650 em configuração 3S com BMS para alimentação do amplificador;
- Fonte de alimentação separada para o Raspberry Pi.

## Estrutura do repositório

```text
├── README.md
├── requirements.txt
├── src/
│   ├── controle_pwm.py
│   └── analise_gravacoes.py
├── dados/
│   └── gravacoes.csv
└── resultados/
    └── resumo_gravacoes.csv
```

## Instalação

A partir da raiz do repositório, em um ambiente Linux com Python 3:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

As dependências são NumPy, SciPy e Matplotlib. As versões exatas utilizadas nos ensaios originais não estão fixadas neste arquivo de dependências.

## Gravações

As 12 gravações utilizadas estão associadas à espécie *Molossus molossus* na plataforma [Xeno-canto](https://xeno-canto.org/). A relação dos arquivos e links de acesso está em `dados/gravacoes.csv`.

Os áudios não são redistribuídos neste repositório. Baixe os arquivos WAV originais, observe a atribuição e as condições de licença de cada gravação na página de origem e coloque-os em uma pasta local `dados/wav/`.

## Execução

### Análise espectral e temporal

```bash
python src/analise_gravacoes.py dados/wav
```

Para gerar gráficos de todas as gravações:

```bash
python src/analise_gravacoes.py dados/wav --todos-graficos
```

O script calcula métricas espectrais e temporais, gera gráficos e exporta resultados em CSV. Por padrão, a gravação XC1063016 é utilizada como exemplo para os gráficos.

### Controle do PWM no Raspberry Pi

Habilite o PWM por hardware na GPIO18 adicionando a configuração abaixo ao arquivo de configuração de boot (por exemplo, `/boot/firmware/config.txt`) e reinicie o dispositivo:

```ini
dtoverlay=pwm,pin=18,func=2
```

Verifique se `/sys/class/pwm/pwmchip0` corresponde ao controlador PWM desejado. O script pressupõe esse caminho e o canal `pwm0`; ajuste-os se necessário. Com o circuito devidamente conectado e a alimentação adequada, execute:

```bash
sudo .venv/bin/python src/controle_pwm.py "dados/wav/ARQUIVO.wav"
```

Substitua `ARQUIVO.wav` pelo nome real da gravação. O programa repete a sequência temporal extraída; pressione Ctrl+C para interromper. A versão disponibilizada do controle PWM é revisada em relação à implementação original dos ensaios.

## Resultados experimentais

| Indicador | Resultado |
|---|---:|
| Gravações processadas | 12 |
| Eventos detectados | 562 |
| Frequências dominantes na banda de interesse | 31,038–46,733 kHz |
| Durações médias dos eventos por gravação | 1,57–4,95 ms |
| Frequência média na saída do amplificador | 39,981 kHz |
| Erro relativo médio de frequência | 0,0656% |
| Amplitude elétrica na saída do amplificador | 4,7–6,9 V |
| Tempo de funcionamento avaliado | 8 h |
| Energia estimada do circuito amplificador | 2,88 Wh |
| Potência média temporal do circuito amplificador | 359,5 mW |

## Limitações

A avaliação concentrou-se no processamento digital, na caracterização elétrica e no consumo energético do circuito amplificador. O consumo do Raspberry Pi não está incluído na estimativa energética. A precisão da detecção dos eventos, a fidelidade temporal do PWM físico, a autonomia máxima das baterias, a emissão acústica e a eficácia biológica ainda requerem validação experimental. Os resultados não demonstram eficácia no controle da praga.

## Direitos e utilização

As gravações pertencem aos respectivos titulares e seguem as licenças informadas no Xeno-canto. Nenhuma licença de código é concedida por este README; a licença do projeto deverá ser definida pelo autor.
