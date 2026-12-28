# Олимпиада MCP для 1С: скорость и точность по операциям

Шесть MCP отвечают на одни и те же вопросы о конфигурации 1С. Агента и языковой модели здесь нет: скрипт сам вызывает инструмент,
засекает время и сверяет ответ с эталоном.

Статья на Инфостарте: [Шесть MCP-серверов для 1С на одних вопросах: кто быстрее и точнее отвечает по Бухгалтерии 3.0 с расширением](https://infostart.ru/1c/articles/2891025/).
Выпуск стенда: v0.4.

| Что нужно | Где |
|---|---|
| Таблицы: общая и по каждой операции, с расширением и без; внешние отчёты и обработки | [RESULTS.md](RESULTS.md) |
| Как мерили: операции, формула места, ошибки, версии, границы | [METHODOLOGY.md](METHODOLOGY.md) |
| Открытый пример: вопросы и ответы на выдуманной конфигурации | [example](example/README.md) |
| Найденные ошибки: issue и PR | [FINDINGS.md](FINDINGS.md) |
| Контрольные суммы закрытого набора вопросов | [CHECKSUMS.md](CHECKSUMS.md) |

Это не продолжение [шуточной олимпиады](../docs/olympiad/README.md): там соревновались сеансы агента на трёх задачах, здесь - сами MCP на
62 операциях (в зачёте 61: у O4.4, поиска по смыслу, нет эталона).

## Участники

| MCP | Проект | Имя в файлах стенда | Как вызывали |
|---|---|---|---|
| code-index-mcp | [Regsorm/code-index-mcp](https://github.com/Regsorm/code-index-mcp) | `regsorm` | [adapters_regsorm.py](adapters_regsorm.py) |
| mcp-1c | [feenlace/mcp-1c](https://github.com/feenlace/mcp-1c) | `feenlace` | [adapters_feenlace.py](adapters_feenlace.py) |
| EDT-MCP | [DitriXNew/EDT-MCP](https://github.com/DitriXNew/EDT-MCP) | `edt` | [adapters_edt.py](adapters_edt.py) |
| rlm-tools-bsl | [Dach-Coin/rlm-tools-bsl](https://github.com/Dach-Coin/rlm-tools-bsl) | `rlm` | [adapters_rlm.py](adapters_rlm.py) |
| unica | [IngvarConsulting/unica](https://github.com/IngvarConsulting/unica) | `unica` | [adapters_unica.py](adapters_unica.py) |
| bsl-analyzer | [itrous/bsl-analyzer](https://github.com/itrous/bsl-analyzer) | `bslan` | [adapters_bslan.py](adapters_bslan.py) |

Спасибо авторам за открытые проекты.

В адаптере словарь `ADAPTERS`: код операции из [METHODOLOGY.md](METHODOLOGY.md#операции), инструмент, параметры и разбор ответа. Словарь
`NO_DATA`, где он есть, перечисляет операции, для которых у MCP нет инструмента, с причиной. Операции, которой нет в `ADAPTERS`, этому MCP не
задавали.

## Файлы

| Файл | Зачем |
|---|---|
| `probe.py` | задаёт вопросы одному MCP, пишет ответы и время |
| `wire.py`, `layout.py` | вызов с дочитыванием страниц; где лежит конфигурация, а где расширение |
| `scoring.py` | сверка ответа с эталоном и переключатели спорных правил |
| `rows.py`, `places.py` | точность и время по операциям, места, общая таблица |
| `marks.py` | находит в ответах пометку «неполный», правила для каждого MCP |
| `spread.py` | насколько расходятся два прогона одного набора |
| `build_index.py`, `rlm_ext_index.py` | раскладка выгрузки и расширения для каждого MCP, построение индексов |
| `external.py`, `external_ways.py` | внешние отчёты и обработки: где лежат у каждого MCP, как о них спросить, способы сверх основных адаптеров |
| `external_run.py`, `external_count.py` | вопросы о внешних объектах одному MCP и сводка по записям |
| `example/table.py` | таблица мест по открытому примеру |
| `fetch.py` | скачивает нужные версии четырёх MCP |
| `configs/` | версии MCP с SHA-256 и две конфигурации стенда |
| `../tests/test_olymp2.py` | проверки на выдуманных ответах, без MCP и без 1С |

## Проверить, что код работает

Нужен весь репозиторий, а не одна папка `olymp2`: код берёт `bench/` и `servers/`. Команды выполняются из корня. Нужны Python 3.11 или новее
и `pyyaml`. MCP, 1С и выгрузка не нужны.

```
python -m unittest tests.test_olymp2
python olymp2/example/table.py
```

Вторая команда считает места на открытом примере. Ответы и участники в нём выдуманы.

## Подготовка

Нужны Windows, Python 3.11 или новее и `pyyaml`. База, платформа 1С, Python с `pywin32` и `claude` не нужны. Если проверяете окружение командой
`python -m bench doctor` из [REPRODUCE.md](../REPRODUCE.md), её строки `MISSING` о них можно пропустить.

Процессоры для MCP задаёт переменная `OLYMP2_MASK`, по умолчанию `3F000`: это логические процессоры 12-17. Если их на компьютере меньше 18,
задайте свои, например `F` - первые четыре.

## Куда что положить

Все три части - это XML-выгрузки конфигуратора, каждая в своей папке:

```
C:/dumps/
  main/                    конфигурация
    Configuration.xml
    Catalogs/  CommonModules/  Documents/ ...
  ext/                     расширение, одно
    Configuration.xml
    CommonModules/ ...
  external/                внешние отчёты и обработки, сколько угодно
    МояОбработка.xml
    МояОбработка/
    МойОтчет.xml
    МойОтчет/
```

Где это лежит, указывают в `machine.yaml` в корне репозитория. Возьмите за основу `machine.example.yaml`:

```yaml
bin_cache: C:/bench/bin       # сюда fetch.py скачает MCP
work: C:/bench/work           # индексы
workspaces: C:/bench/ws       # рабочие копии выгрузки
results: ./results
rg: rg
affinity: {heavy: "FF000", timing: "55"}
configs:
  bp-3.0.210.11:              # имя записи менять нельзя, выгрузка может быть любой
    xml: C:/dumps/main
    ext: C:/dumps/ext
    external: C:/dumps/external
```

| Что | Как выгрузить | Строка в `machine.yaml` | Без строки |
|---|---|---|---|
| Конфигурация | `1cv8 DESIGNER ... /DumpConfigToFiles C:\dumps\main` | `xml` | обязательна |
| Расширение | `1cv8 DESIGNER ... /DumpConfigToFiles C:\dumps\ext -Extension <имя>` | `ext` | замер только без расширения, `--variant main` |
| Внешние объекты | `1cv8 DESIGNER ... /DumpExternalDataProcessorOrReportToFiles C:\dumps\external <файл .epf или .erf>` | `external` | раздел о внешних объектах не запускается |

Рабочие копии для каждого MCP скрипты собирают сами, раскладывать файлы под конкретный MCP не нужно. Исключения - bsl-analyzer и EDT-MCP, о них
ниже. Относительный путь считается от корня репозитория. То же можно указать ключами команд: `--ext-dir`, `--main`, `--objects`, ключ важнее
`machine.yaml`.

## Запустить открытый набор

22 вопроса с ответами на выдуманной конфигурации. Полный набор закрыт, см. [CHECKSUMS.md](CHECKSUMS.md).

| Часть | Выгрузка | Вопросы |
|---|---|---|
| Конфигурация | [example/dump/base](example/dump/base) | 11 в [questions.json](example/questions.json) |
| Расширение | [example/dump/ext](example/dump/ext) | 4 там же |
| Внешняя обработка | [example/external](example/external) | 7 в [external-questions.json](example/external-questions.json) |

Скопируйте `olymp2/example/machine.sample.yaml` в корень репозитория под именем `machine.yaml`: пути к образцу там уже указаны. Затем из корня:

```
python olymp2/fetch.py --variant ext --only regsorm feenlace
python olymp2/build_index.py --variant ext --only regsorm,feenlace --skip-space-check
python olymp2/probe.py regsorm --variant ext --questions olymp2/example/questions.json --out olymp2/runs/demo/regsorm.json
python olymp2/probe.py feenlace --variant ext --questions olymp2/example/questions.json --out olymp2/runs/demo/feenlace.json
python olymp2/places.py olymp2/runs/demo --questions olymp2/example/questions.json

python olymp2/external_run.py regsorm --questions olymp2/example/external-questions.json --out olymp2/runs/demo-external/regsorm-1.json
python olymp2/external_run.py feenlace --questions olymp2/example/external-questions.json --out olymp2/runs/demo-external/feenlace-1.json
python olymp2/external_count.py olymp2/runs/demo-external
```

Должно получиться: в таблице мест 11 операций, у обоих MCP верны 11 из 11. По внешней обработке у code-index-mcp верны 7 из 7, у mcp-1c - 6 из 7.
Операций 11, а не 15, потому что у mcp-1c для четырёх нет инструмента.

Без `--skip-space-check` скрипт и для образца требует около 19 ГБ свободного места. Время на образце ничего не значит: в нём 7 модулей.

## Замерить на своей выгрузке

Папки и строки `machine.yaml` описаны в разделе [«Куда что положить»](#куда-что-положить). Для своей выгрузки укажите другие `work` и `workspaces`, не
те, что у образца. Если позже смените выгрузку, удалите папки `bp-3.0.210.11-main` и `bp-3.0.210.11-ext` в `workspaces` и в `work\homes`, иначе
останутся старая копия и старый индекс. Команды выполняются из корня репозитория.

1. Напишите вопросы: формат описан в [example](example/README.md). Наш полный набор закрыт.
2. Скачайте MCP: `python olymp2/fetch.py --variant ext`. Обычный `python -m bench fetch` этих версий не знает.
3. Постройте индексы. `--dry-run` покажет папки и команды, ничего не меняя:
   ```
   python olymp2/build_index.py --variant main --dry-run
   python olymp2/build_index.py --variant main
   python olymp2/build_index.py --variant ext
   python olymp2/rlm_ext_index.py
   ```
   `main` - конфигурация без расширения, `ext` - вместе с ним, это два отдельных замера. Последняя команда нужна только rlm-tools-bsl с расширением.
   Без `--only` строятся индексы всех четырёх MCP. Выбрать часть: `--only regsorm,feenlace` (у `fetch.py` список через пробел). Для unica нужна
   папка `runtimes\bsl-analyzer`: её скачивает сам плагин при первом сеансе агента. Скопируйте её туда, куда укажет сообщение об ошибке.
4. Задайте вопросы, по одному MCP за раз:
   ```
   python olymp2/probe.py regsorm --variant main --questions my.json --out olymp2/runs/my/regsorm.json
   python olymp2/probe.py regsorm --variant ext --questions my-ext.json --out olymp2/runs/my-ext/regsorm.json
   ```
   Каждый вопрос задаётся всеми способами адаптера и в два круга, `r1` и `r2`. В счёт идёт первый. `0/1` в строке - режим и номер способа.
   Вердикты: `ok` - верно, `missed` - не всё, `extra` - есть лишнее, `WRONG` - неверно, `silent` - пусто вместо «не найдено», `unreadable` - ответ
   не разобран. Операции, для которых у MCP нет адаптера, перечислены в начале: `no adapter, not asked`.
5. Соберите таблицу: `python olymp2/places.py olymp2/runs/my --questions my.json`. Результат в `olymp.md` и `olymp.json` той же папки.
6. Повторите запуск: команды шага 4 с ключом `--replies` и другим именем файла, `r1-regsorm.json`. Дальше `places.py` сам засчитает только
   ответы, верные в обоих запусках; без повтора он считает по основному прогону и пишет об этом. Пометки «неполный» собирает
   `python olymp2/marks.py olymp2/runs/my --questions my.json`. Чтобы они вошли в расчёт, укажите `marks.json` в файле
   `--conf`: `{"questions": "my.json", "marks": "olymp2/runs/my/marks.json"}`. Пути считаются от этого файла, здесь он лежит рядом с `my.json`.
   Остальные ключи описаны в начале `places.py`. Насколько разошлись два запуска, покажет `spread.py`: ему нужны две папки с файлами `regsorm.json` и так далее.

Два MCP стенд не ставит сам:

- **bsl-analyzer.** Путь к программе - в переменной `BSL_ANALYZER`. Нужна папка, где выгрузка лежит в `src/cf`, расширение в
  `src/cfe/<имя>`, а рядом `bsl-analyzer.toml`; какой должна быть его часть `[source]`, подскажет сама ошибка запуска. Дальше
  `python olymp2/probe.py bslan --dump <папка> [--ext <имя>] --questions my.json --out olymp2/runs/my/bslan.json`.
- **EDT-MCP.** Откройте 1C:EDT с плагином, дождитесь сборки проекта, затем
  `python olymp2/probe.py edt --url http://127.0.0.1:8790/mcp --project <проект> [--ext <имя> --ext-project <проект>] --questions my.json --out olymp2/runs/my/edt.json`.

## Внешние отчёты и обработки

`external_run.py` сам собирает рабочую папку: копирует выгрузку, кладёт внешние объекты туда, где их видит этот MCP, строит индекс и задаёт вопросы.
Конфигурация и папка объектов берутся из `machine.yaml`, строки `xml` и `external`:

```
python olymp2/external_run.py regsorm --questions my-external.json --out olymp2/runs/my-external/regsorm-1.json
python olymp2/external_count.py olymp2/runs/my-external
```

- `--objects` и `--main` заменяют строки `external` и `xml`.
- `--work` - место для рабочих папок, по умолчанию папка `external` внутри `work`. Выгрузка копируется туда для каждого MCP: для типовой это несколько гигабайт.
- `--alone` - обработка без конфигурации.
- Второй и третий запуск - та же команда с `regsorm-2.json` и `regsorm-3.json`: рабочая папка и индекс уже готовы. `external_count.py` засчитывает
  вопрос, если один и тот же способ верен во всех запусках.
- Запуск на занятой машине называют ключом `--day N`, правило описано в [METHODOLOGY.md](METHODOLOGY.md#внешние-отчёты-и-обработки).
- MCP: `regsorm`, `rlm`, `feenlace`, `unica`, `bslan`. Для unica нужен ещё `--ready-method Модуль.Метод`: по этому методу видно, что граф вызовов построен.

Записи прогонов лежат в `olymp2/runs/` и в git не попадают: в ответах есть код типовой конфигурации.
