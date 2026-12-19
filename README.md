# mcp1c-aya-bench

[![Инфостарт](https://infostart.ru/bitrix/templates/sandbox_empty/assets/tpl/abo/img/logo.svg)](https://infostart.ru/1c/articles/2875527/)

Статья на Инфостарте с результатами замера: https://infostart.ru/1c/articles/2875527/

Воспроизводимый стенд для сравнения MCP-серверов и других инструментов ИИ-агента при разработке на
1С:Предприятие. Агент решает мини-задачи разработчика, ответ проверяется скриптом по эталону, без модели-судьи.

**In short.** A reproducible benchmark of MCP servers for 1C:Enterprise development. A coding agent solves small
developer tasks on a real configuration dump; every answer is checked by a script against ground truth computed from
the dump and the infobase, with no LLM judge. Servers, models, clients and tasks are YAML files; releases are pinned by
SHA-256.

[Как проверить свой MCP](#как-проверить-свой-mcp) · [Как повторить](REPRODUCE.md) ·
[Как добавить задачу или сервер](CONTRIBUTING.md) · [Какие данные куда уходят](PRIVACY.md) · [Безопасность](SECURITY.md)

Стабильная версия — последний [выпуск](https://github.com/AleChief/mcp1c-aya-bench/releases) (ветка `main`); разработка идёт
в ветке `develop`, pull request — туда.

## Статьи и выпуски стенда

| Статья на Инфостарте | Конфигурация | Серии | Выпуск стенда |
|---|---|---|---|
| [Все ли MCP для 1С одинаково полезны: разбор четырёх популярных и их болячек](https://infostart.ru/1c/articles/2862662/) | - | обзор без замера стендом | - |
| [Сравнение MCP-серверов для 1С: code-index-mcp, unica, feenlace, rlm-tools-bsl и EDT-MCP на одних задачах](https://infostart.ru/1c/articles/2875527/) | 1С:Бухгалтерия 3.0.210.11 | `bp-v1*` | v0.1 |
| [MCP-серверы для 1С: ошибки есть у всех актуальных версий, и что изменили исправления в code-index-mcp и feenlace](https://infostart.ru/1c/articles/2882039/) | 1C:ERP WE (English code) 2.6.3.45 | `erp-we-v2`, `erp-we-links`, ответ MCP без агента | v0.2, EDT-MCP - v0.2.2 |

Числа статьи относятся к её выпуску стенда. Список проверок и команды ниже обновляются, когда находятся новые ошибки
или выходят новые версии MCP, поэтому статьи ссылаются сюда, а не повторяют их.

## Как проверить свой MCP

[20 частых находок в MCP-серверах для 1С и как их проверить](docs/MCP-CHECKS.md) — проверки, которые можно повторить на
любом MCP вручную: ложный ноль, одноимённые методы, обрезка без признака, отставание индекса, регистр и написание
имени, вызовы через переменную модуля и другие.

Часть проверок стенд делает скриптами, без агента и без модели: вопрос уходит прямо в инструмент MCP, ответ
сверяется с эталоном из выгрузки. Сейчас набор собран для ERP WE; сначала нужны замороженные наборы из раздела
[Серия ERP WE](#серия-erp-we-английский-код).

```
python tools/recount.py erp-we-2.6.3.45                                    # эталон вызывающих для промахов: <work>/probe/recount.json
python tools/fullprobe.py freeze erp-we-2.6.3.45 --set cases.json          # вопросы и эталон из вашей выгрузки
python tools/fullprobe.py run <mcp> <версия> erp-we-2.6.3.45 --set cases.json --out full.json
python tools/fullprobe.py table full.json other.json                        # сводка по видам вопросов, версии рядом
python tools/negprobe.py <mcp> <версия> erp-we-2.6.3.45 --n 10 --edits --settle 5 --out neg.json   # ложный ноль, отставание индекса
```

`<mcp>` — каталог в `servers/` (`regsorm`, `feenlace`, `rlm`, `unica`, `edt-mcp`), `<версия>` — ключ из его `server.yaml`.
EDT-MCP стенд не запускает: 1C:EDT с плагином должна быть открыта, проект `ERPWE` собран (состояние `ready` в
`list_projects`), адрес сервера берётся из `mcp.url` манифеста.
У code-index-mcp с 1.20.0 есть отбор вызывающих по модулю, его включает `--ask regsorm+glob`. Чтобы добавить свой MCP,
нужны манифест `servers/<id>/server.yaml` и функции, которые задают вопрос его инструментам (`bench/serverprobe.py`,
словарь `ASK`).

## Что в серии `bp-v1`

| Что | Значение |
|---|---|
| Конфигурация | 1С:Бухгалтерия предприятия, ред. 3.0, выпуск 3.0.210.11, демо-база того же выпуска |
| Модель | Claude Sonnet 5.5 (`claude-sonnet-5-5`), точный идентификатор пишется в каждый сеанс |
| Клиент | Claude Code 2.1.346, `claude -p`, вход по подписке, без пользовательских `CLAUDE.md` |
| Повторы | три на каждый экземпляр задачи |
| Серверы | code-index-mcp (Regsorm, bsl-indexer) 1.18.0 и 1.19.15; unica 0.17.0 (стабильный канал) и 0.18.0-alpha.20; feenlace mcp-1c 1.24.7 и сборка 1.25.1+ (с живой базой и без); rlm-tools-bsl 1.53.0 (со второй моделью Claude Haiku 5.5 и без); EDT-MCP 2.30.1 (плагин в 1C:EDT 2026.2.2) |
| Без сервера | только встроенные инструменты клиента (базовая линия) и набор навыков: часть cc-1c-skills для чтения выгрузки плюс свои правила поиска. Правила писал автор задач, поэтому результат набора — ориентир сверху, а не соперник серверам на равных |

Каждый сервер идёт в двух видах: вместе со встроенным поиском клиента и «только сервер», где встроенного поиска нет
(Grep и Glob закрыты, Read по пути открыт). Первый показывает, возьмёт ли агент сервер сам; второй — что сервер даёт,
когда кроме него искать нечем.

### Серии

| Файл | Что | В статье |
|---|---|---|
| `suites/bp-v1-readme.yaml` | основной режим: сервер настроен по рекомендациям авторов (плагин, правила, хук, база), встроенный поиск доступен; 16 задач уровня 2 | таблица 5.1 |
| `suites/bp-v1-readme-only-find.yaml` | то же, «только сервер», 6 задач поиска связей | таблица 5.2 |
| `suites/bp-v1-skills.yaml` | набор навыков без сервера | строка «Агент + навыки» |
| `suites/bp-v1.yaml`, `bp-v1-l2.yaml` | серверы без настройки по README и без обходов; уровни 1 и 2 | нет, для сравнения |
| `suites/bp-v1-only-find.yaml`, `bp-v1-l2-only-find.yaml` | «только сервер» без настройки по README | нет, для сравнения |

Варианты с поправками стенда помечены в имени: `+fix` (прослойка Tasks для unica, `tools/mcp_strip_tasks.py`),
`+wait` (повтор вызова до готовности индекса feenlace, `tools/mcp_wait_ready.py`), `+rules` (наши правила для агента).

## Что меряется

Задачи разбиты на блоки, у каждого два уровня сложности:

1. **Найти и объяснить** — регистры документа, подписки на события, кто вызывает метод общего модуля (с одноимёнными
   методами в других модулях).
2. **Доработать запрос** — добавить поле или отбор через ссылку, соединение с регистром сведений; результат запроса
   агента сравнивается с эталонным в демо-базе.

В плане — доработка кода по сигнатуре со скрытыми тестами, проверка чужого кода с заложенными дефектами и исправление
дефекта по симптому.

Метрики берутся из журнала сеанса и проверки, а не со слов агента: зачёт, полнота и точность, время, токены, вызовы и
ошибки инструментов.

**Как засчитывается.** Поиск связей: ответ в JSON, множество найденного сравнивается с эталоном, зачёт при полноте и
точности не ниже 0,9 (вызывающие — по паре «файл + процедура», подписки — по имени). Доработка запроса: запрос вынимается
из модуля и выполняется в копии демо-базы; колонки сравниваются по имени без учёта порядка, лишних колонок быть не
должно, строки сравниваются как мультимножество. Каждая задача идёт трижды; в таблицах первое число — решённые сеансы,
в скобках — уникальные задачи, решённые хотя бы в двух прогонах из трёх. Сеанс, который закончился ошибкой API или начался без подключённого сервера, не оценивается, а
повторяется.

## Как устроено

Каждая ось меняется файлом YAML, без правки кода:

| Ось | Где |
|---|---|
| модель | `models/*.yaml` |
| агент-клиент | `clients/*.yaml` |
| набор инструментов (серверы + встроенные инструменты клиента) | `toolsets/*.yaml`, `servers/<id>/server.yaml` |
| навыки агента | `skillsets/*.yaml`, `skills/` |
| конфигурация и база | `configs/*.yaml` + пути в локальном `machine.yaml` |
| задачи | `tasks/<блок>/<шаблон>/task.yaml` |
| серия прогона | `suites/*.yaml` |

Эталон считается генераторами (`generators/`) из выгрузки конфигурации пользователя, поэтому в репозитории нет данных
типовых конфигураций, а задачи не привязаны к версии.

## Быстрый старт

```
copy machine.example.yaml machine.yaml     # пути к выгрузке, базе, кэшу выпусков
python -m bench doctor
python -m bench fetch                      # выпуски серверов, сверка SHA-256
python -m bench freeze bp-3.0.210.11 bp-v1 # экземпляры задач и эталон
python -m bench run suites/bp-v1-readme.yaml
python -m bench report bp-v1
```

Что нужно на машине, сколько это идёт и чем ваш результат может отличаться — [REPRODUCE.md](REPRODUCE.md).

## Серия ERP WE (английский код)

| Что | Значение |
|---|---|
| Конфигурация | 1C:ERP WE (English code) 2.6.3.45 с демо-данными, платформа 8.3.27 |
| Модель и клиент | Claude Haiku 5.5, Claude Code 2.1.348-2.1.351, три прогона на задачу |
| MCP | code-index-mcp 1.18.0 и 1.20.0, feenlace 1.24.7 и сборка основной ветки `1bfee22` (1.25.1+), rlm-tools-bsl 1.53.0, unica 0.18.0, EDT-MCP 2.31.1 (отдельной серией); каждый настроен по README проекта |
| `suites/erp-we-v2.yaml` | поиск связей, доработка запросов, правка сигнатуры с поиском вызовов, регрессия по найденным дефектам |
| `suites/erp-we-links.yaml` | связи, которых нет в тексте модуля: метод, вызванный по имени из строки, подписки через определяемый тип |

Наборы задач замораживаются из вашей выгрузки тем же выпуском, по одному шаблону, под именами, которые ждут серии:

```
python -m bench freeze erp-we-2.6.3.45 erp-we-v1 --block find-2
python -m bench freeze erp-we-2.6.3.45 erp-we-v1 --block query-2           # эталон запросов считается в демо-базе
python -m bench freeze erp-we-2.6.3.45 erp-we-v1 --task regress.callers-via-variable
python -m bench freeze erp-we-2.6.3.45 erp-we-v1 --task regress.definition-by-name
python -m bench freeze erp-we-2.6.3.45 erp-we-v1 --task regress.kind-naming
python -m bench freeze erp-we-2.6.3.45 erp-we-impact-v1 --task impact.add-parameter
python -m bench freeze erp-we-2.6.3.45 erp-we-impact-v2 --task impact.add-parameter-common-name
python -m bench freeze erp-we-2.6.3.45 erp-we-impact-v2 --task impact.add-parameter-implicit
python -m bench freeze erp-we-2.6.3.45 erp-we-impact-v2 --task impact.remove-unused
python -m bench freeze erp-we-2.6.3.45 erp-we-links-v2 --task regress.callers-by-name-string
python -m bench freeze erp-we-2.6.3.45 erp-we-links-v2 --task regress.subscriptions-via-type
```

Ответ MCP без агента и агент с MCP:

```
python -m bench probe erp-we-2.6.3.45 <mcp> <версия> --frozen erp-we-v1 erp-we-impact-v1 erp-we-impact-v2 --name erp-we-v2 --checks
python tools/regprobe.py <mcp> <версия> erp-we-2.6.3.45 --out reg.json
python -m bench run suites/erp-we-v2.yaml
python -m bench run suites/erp-we-links.yaml
python -m bench report erp-we-v2
python -m bench claims suites/erp-we-v2.yaml                               # места из ответов агента по выгрузке
```

EDT-MCP в серии агента работает с проектом EDT, импортированным из рабочей копии слота: стенд создаёт её при первом
запуске (`mcp1c-aya-ws/erp-we-2.6.3.45/edt-mcp-<версия>`), проект импортируется оттуда в отдельную рабочую область 1C:EDT
(`1cedtcli -data <область> -command import --project <рабочая копия>`), затем EDT запускается с плагином и ждёт `ready`.
После каждого сеанса стенд возвращает изменённые агентом файлы и просит EDT перечитать их (`after_reset: revalidate_objects`
в манифесте), а проверка правок идёт по срезу в раскладке выгрузки XML.

## Результаты

Сводные таблицы серии — в выпуске к статье (Releases). Журналы сеансов в репозиторий и в выпуск не кладутся: в них куски
кода типовой конфигурации 1С.

## Лицензия

MIT, см. `LICENSE` и `NOTICE`.
