# Maré Alta Festival

Fatia vertical jogável de um jogo de corrida arcade-simulação para celular, feita em **Godot 4.7** (renderizador Mobile, Jolt Physics, GDScript tipado). Um circuito costeiro de 2,5 km ao pôr do sol, um cupê original e a piloto Nara.

Os modelos, as texturas, o céu e o áudio são originais, gerados pelos scripts em `tools/`. Nada foi copiado de outros jogos ou marcas.

![Tela do festival](docs/titulo.jpg)

| Perseguição | Cabine |
|---|---|
| ![Drift](docs/corrida.jpg) | ![Cabine](docs/cabine.jpg) |

## Como jogar no computador

1. Instale o **Godot 4.7** (edição padrão, sem .NET). O projeto foi testado no 4.7.2.
2. Extraia o .zip e importe o `project.godot`.
3. Espere a primeira importação terminar e aperte **F5**.

## Controles

| Ação | Toque | Teclado | Gamepad |
|---|---|---|---|
| Acelerar | ACELERA | W ou ↑ | RT ou A |
| Frear / ré | FREIO/RÉ | S ou ↓ | LT |
| Virar | setas, volante ou inclinação | A/D ou ←/→ | analógico ou direcional |
| Freio de mão (drift) | DRIFT | Espaço | B |
| Nitro | NITRO | Shift ou N | X |
| Trocar câmera | ícone de câmera | C | Y |
| Voltar para a pista | seta circular | R | Back |
| Pausa | ícone de pausa | Esc ou P | Start |

- O tipo de direção por toque é escolhido na tela inicial ou na pausa. Na pausa dá para inverter a inclinação.
- Câmeras: perseguição, distante, capô e cabine.
- O nitro recarrega rápido durante o drift.
- **Gráficos: desempenho** reduz a resolução 3D e as sombras e desliga o brilho. Use se o aparelho não segurar 60 FPS.
- **Mostrar FPS**, no menu de pausa (ou F3), liga o contador.

## Jogar no celular

O pacote ainda **não inclui um APK**: o ambiente onde o projeto foi montado não tinha os modelos de exportação para Android. Há três caminhos, e nenhum deles foi testado.

**1. GitHub Actions (o APK é montado no GitHub)**

1. Crie um repositório no GitHub e envie o conteúdo desta pasta, incluindo a pasta oculta `.github`.
2. Abra a aba **Actions**, escolha **APK Android** e aguarde (também há o botão *Run workflow*).
3. Baixe o artefato `mare-alta-apk`, descompacte e instale o APK no celular.

Cada execução assina o APK com uma chave de depuração nova. Desinstale a versão anterior antes de instalar outra.

**2. Editor do Godot no próprio Android**

Baixe o editor para Android em <https://godotengine.org/download>, extraia o projeto no aparelho, importe o `project.godot` e aperte Play. Para gerar o APK ali, instale os modelos de exportação pelo gerenciador do editor e use *Projeto > Exportar > Android*.

**3. PC com Android SDK**

Configure o JDK 17 e o Android SDK conforme o [guia oficial](https://docs.godotengine.org/en/stable/tutorials/export/exporting_for_android.html) e exporte pelo preset **Android** (arm64), que já está no projeto:

```bash
godot --headless --path . --export-debug "Android" build/mare_alta.apk
```

**iOS:** há um preset "iOS", mas exportar exige um Mac com Xcode e uma conta de desenvolvedor Apple. Não foi testado.

## O que está implementado

- **Carro:** suspensão independente por raycast (`RigidBody3D`), barra estabilizadora, transferência de peso, tração integral, câmbio automático de 6 marchas, drift com contra-esterço assistido e nitro.
- **Pisos:** asfalto, terra (do metro 1222 ao 1676), cascalho, grama e areia, cada um com aderência própria. Poças reduzem a aderência.
- **Visual:** materiais PBR, asfalto molhado, pintura com verniz, sujeira progressiva, faróis e luz de freio reativos, céu HDR, tonemapping ACES, vegetação em `MultiMeshInstance3D`.
- **Efeitos:** fumaça, poeira, respingos, faíscas, chama do nitro e marcas de pneu.
- **Áudio:** motor em três camadas por RPM, pneus, vento, batidas, interface e música.
- **Interface:** velocímetro, marcha, RPM, minimapa, cronômetro, melhor volta salva e menu de pausa.
- **Piloto:** `.glb` com 24 juntas e textura PBR gerada em 4K (limitada a 2K na importação). Mãos no volante por IK e cabeça inclinando nas curvas, sem ossos de dedos.

Para o .zip caber no limite de envio, as texturas da piloto vêm em 2K. Os originais 4K estão em `mare-alta-texturas-4k.zip`: para usá-los, extraia por cima do projeto. É opcional, porque o jogo já importa em 2K.

## Orçamento e medições

Limites em `tests/budgets.json`, medidos com `tests/frame_stats.gd`:

| Medida | Limite | Corrida | Tela do festival |
|---|---|---|---|
| Draw calls | 180 | 110 | 99 |
| Primitivas | 350 mil | 140 mil | 226 mil |
| Memória de textura | 160 MB | 81 MB | 109 MB |
| Memória de vídeo | 320 MB | 143 MB | 169 MB |
| Memória estática | 260 MB | 98 MB | 93 MB |

No circuito inteiro, o pior caso foi de 123 draw calls e 167 mil primitivas (`tests/draw_sweep.gd`).

**Os 60 FPS não foram confirmados em aparelho.** As medições foram feitas em um computador sem GPU, com texturas de desktop: servem para o orçamento, não para o tempo de quadro. No celular, ligue **Mostrar FPS** na pausa; se ficar abaixo de 60, troque para **Gráficos: desempenho**.

## Testes

```bash
godot --headless --path . --import
godot --headless --path . --fixed-fps 60 --script res://tests/test_runner.gd
godot --headless --path . --fixed-fps 120 --script res://tests/drive_test.gd
godot --headless --path . --script res://tests/skill_checks/check_scripts_compile.gd
godot --headless --path . --script res://tests/skill_checks/check_audio_buses.gd
godot --headless --path . --script res://tests/skill_checks/check_3d_scene.gd -- res://scenes/world.tscn
python3 tests/skill_checks/check_godot_project.py .
```

Estes precisam de uma tela (ou `xvfb`):

```bash
godot --fixed-fps 30 --path . --script res://tests/draw_sweep.gd -- --no-countdown --touch
godot --path . --script res://tests/frame_stats.gd -- res://scenes/race.tscn 120 16.67 --autopilot
```

Para ver o carro dirigindo sozinho: `godot --path . res://scenes/race.tscn -- --autopilot`.

O `check_3d_scene.gd` aponta objetos "atrás da câmera" nas cenas de corrida e de título. É o esperado em um mundo estático visto de um só ponto.

## Estrutura

```
scenes/    título, corrida, mundo e carro
scripts/   core, car, pilot, ui, fx, audio, world
shaders/   asfalto, pintura do carro e outros materiais
assets/    modelos, texturas, céu, áudio, fonte e dados da pista
tools/     geradores de todos os assets
tests/     testes, capturas, orçamento e checagens das skills
```

## Regenerar os assets

Precisa de Python 3 com `numpy scipy pillow trimesh scikit-image xatlas fast-simplification` e do `ffmpeg`. Rode nesta ordem:

```bash
python3 tools/gen_textures.py
python3 tools/gen_sky.py
python3 tools/gen_track.py
python3 tools/gen_world.py
python3 tools/gen_car.py
python3 tools/gen_scenes.py
python3 tools/gen_audio.py
python3 tools/gen_pilot.py
godot --path . --script res://tools/render_poster.gd   # precisa de tela
python3 tools/gen_poster.py
```

## Limitações conhecidas

- Carro e piloto são gerados por código: o visual é estilizado, não fotorrealista.
- A piloto tem lábios um pouco brilhantes, gola levemente serrilhada e orelhas que se destacam sob a luz de recorte.
- As poças refletem o céu, mas não o carro nem o cenário.
- O toque foi testado só com eventos simulados. A inclinação (acelerômetro) não foi testada.
- O áudio é todo sintetizado.
- Não há adversários: é um contra-relógio.

## Piloto via Fil (opcional)

O Fil não estava disponível, então **nenhum crédito foi gasto e nenhuma cotação foi feita**. Se quiser trocar a piloto por um modelo gerado:

1. Faça a cotação com `max_credits: 0` antes de executar.
2. Conceito (`gpt-image-2.6-flare`), com este prompt:

   > Original character, adult woman racing driver, warm brown skin, dark curly hair tied in a high puff. Fitted teal racing suit with white chest panel and coral stripes, black gloves and boots. Full body, front view, A-pose, arms slightly away from the torso, flat neutral lighting, plain light gray background, no logos, no brands, not based on any existing character or person.

3. Modelo (`meshy-7.1`, `4k`) e depois `meshy-rig`.

A referência de custo da skill é de cerca de 85 a 100 créditos no total. Não é uma cotação.

`scripts/pilot/pilot.gd` espera as malhas `Body`, `Face`, `Hair` e `Helmet` e juntas com nomes como `Hips`, `Spine`, `Head` e `LeftForeArm`. Um modelo do Meshy precisará de adaptação.

## Licenças

- Fonte Montserrat: SIL Open Font License (`assets/fonts/OFL.txt`).
- Scripts de checagem em `tests/skill_checks/` e a base do `frame_stats.gd`: Apache-2.0, do pacote *awesome-gamedev-agent-skills* (`tests/skill_checks/LICENSE` e `NOTICE`).
