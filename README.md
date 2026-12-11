# training-video — плъгин „Обучително видео“ за Claude Code

Обучително видео с глас на български по зададени материали (PDF, документи, Google Drive, линкове) или по кода на продукт. Агентът пита каквото трябва, пише сценарий, иска одобрения (сценарий → глас → ударения → визия), озвучава и проверява гласа, прави слайдовете или записа и субтитрите.

**Гласът е Глас БГ** ([bgmtts](https://huggingface.co/monydochev/bgmtts), BRAIN++, MIT): български, женски и мъжки глас, работи на процесора на компютъра — без ключ, без акаунт, без сметка. Кодът на bgmtts (`skills/training-video/vendor/`) и трите модела, които ползва (`skills/training-video/models/`, около 30 MB), са част от плъгина — при озвучаване нищо не се тегли и не трябва да се разрешават други сайтове. Единственото изискване са библиотеките `numpy` и `onnxruntime` от PyPI; `doctor.py` дава реда за инсталиране. Видеото е винаги на български — друг език не се предлага.

## Инсталиране

Лично:

```
claude plugin marketplace add erida-ai/training-video
claude plugin install training-video@erida-training-video
```

За целия екип (собственик на организацията, claude.ai → Organization settings → Claude Code → Managed settings):

```json
{
  "extraKnownMarketplaces": {
    "erida-training-video": { "source": { "source": "github", "repo": "erida-ai/training-video" }, "autoUpdate": true }
  },
  "enabledPlugins": { "training-video@erida-training-video": true }
}
```

За рендера: `package.json` + `package-lock.json` (Playwright 1.63.0) — Claude Code ги инсталира сам при инсталиране на плъгина; Chromium: `npx playwright install chromium` (скилът го предлага). При работа от клонирано repo: `npm ci`.

**Проект.** Проект е папката, в която работи Claude Code (repo на продукт или папка с документи). Скилът оставя в нея само `.training-video/project.json` (id и име, без тайни — може да е в git, за да има проектът един id за екипа): `key.py note <папката>`. Ключове не са нужни.

Нужни са ffmpeg, Node.js и пакетът `bgmtts`; скилът ги проверява (`doctor.py <проект>`) и дава командата за инсталиране за тази система.

### Windows 10/11

- Claude Code работи и с PowerShell, и с Git Bash; скилът няма нужда от Git Bash.
- Инсталиране (`doctor.py` дава същите команди): `winget install -e --id Python.Python.3.12`, `winget install -e --id Gyan.FFmpeg`, `winget install -e --id OpenJS.NodeJS.LTS`, по желание poppler за PDF. След инсталиране — рестарт на Claude Code (новият PATH).
- Python се пуска с `python` или `py -3` (на Windows `python3` обикновено е само препратка към Microsoft Store); `doctor.py` казва коя команда работи.
- Проверка на нова машина: `python -B skills/training-video/tests/smoke.py` (без мрежа и без разходи) — при работа от клонирано repo.
- Библиотеките на гласа в същия Python: `python -m pip install "numpy" "onnxruntime>=1.17"` (за общ интерпретатор — с `--user`).

## Структура

```
.claude-plugin/          plugin.json, marketplace.json (repo-то е и marketplace, и плъгин)
skills/training-video/
  SKILL.md               ходът на агента
  reference/             глас и качество, сценарий, режим „по материали“, режим „по код“
  languages/bg.json      глас по подразбиране, темпо, подсказки за изговора
  scripts/               tvlib (глас, проекти), key (белег на проекта), tts, narrate, voices (проби на гласовете + отчет), stress (ударения), cost, lines, srt, sheets, doctor, extract
  tests/                 smoke.py — целият път без мрежа (слайдове, запис, монтаж, субтитри) за проверка на машина
                         render_test.py — дълги видеа: предупрежденията на lines.py, рендер по глави (продължаване, --chapters), заключване, OVERFLOW, повреден вход
  deck/                  слайдове → видео: render.cjs, deck.js (анимации), base.css (компоненти), catalog/ (пример за всеки компонент)
  screencast/            запис на уеб приложение като роля: survey.cjs (оглед), record.cjs, product.cjs (адаптер, роли), helpers.cjs, overlay.js, cards.cjs, assemble.py, adapter-template.cjs
themes/
  neutral/               тема по подразбиране
  _пример/               шаблон + какви материали трябват за нова тема
```

## Поддръжка

- **Нова тема:** копирайте `themes/_пример/` като `themes/<име>/` и следвайте README-то вътре. Проверка: `node skills/training-video/deck/render.cjs --catalog <име>` → кадри на всеки компонент в `~/.training-video/catalog/<име>/build/stills/`.
- **Глас:** bgmtts е вграден — код в `skills/training-video/vendor/bgmtts` (лиценз `vendor/LICENSE-bgmtts`), модели в `skills/training-video/models/` (`text.int8.onnx`, `decoder.int8.onnx`, `stress_small.onnx`); гласовете са `woman` и `man` (`voices.py`), по подразбиране `voice` от `languages/bg.json`. Нова версия на bgmtts: сменете `TTS_VERSION` в `scripts/tvlib.py`, разпакетирайте wheel-а в `vendor/` и сменете трите модела от https://huggingface.co/monydochev/bgmtts.
- **Език:** гласът е само български. Моделът за друг език е друг backend в `tvlib.speak()` — не се поддържа.
- **Профил на продукт** за режим „по код“ живее в repo-то на продукта: `.training-video/profile.md` + `adapter.cjs` (вход, роли, данни) + скриптове за демо стека и примери. Шаблон: `skills/training-video/screencast/adapter-template.cjs`.
- Проверка на плъгина: `claude plugin validate .`
