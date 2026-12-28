# Найденные ошибки

Сообщения (issue) и правки (PR) автора стенда в шести проектах, состояние на 26.12.2026, 12:06. Список собран по GitHub, заголовки приведены как есть.
Здесь всё, что отправлено в эти проекты, а не только найденное в этом замере: часть замечаний старше и относится к прежним статьям.

Число не говорит о качестве проекта: чем больше операций у MCP и чем дольше его проверяли, тем оно больше. Мелкие сообщения на одну тему, собранные в одно, посчитаны один раз.

| Проект | Отправлено | Осталось открыто |
|---|---|---|
| [code-index-mcp](https://github.com/Regsorm/code-index-mcp) | 177 | 11 |
| [mcp-1c](https://github.com/feenlace/mcp-1c) | 113 | 0 |
| [EDT-MCP](https://github.com/DitriXNew/EDT-MCP) | 134 | 18 |
| [rlm-tools-bsl](https://github.com/Dach-Coin/rlm-tools-bsl) | 19 | 18 |
| [unica](https://github.com/IngvarConsulting/unica) | 44 | 42 |
| [bsl-analyzer](https://github.com/itrous/bsl-analyzer) | 136 | 46 |
| Всего | 623 | 135 |

## code-index-mcp

### Issue

| № | Дата | Заголовок | Состояние |
|---|---|---|---|
| [#223](https://github.com/Regsorm/code-index-mcp/issues/223) | 25.12.2026 | `code-index-guard` путает образец поиска с путём | открыто |
| [#222](https://github.com/Regsorm/code-index-mcp/issues/222) | 25.12.2026 | Неудачная запись под демоном: пустая папка `ready`, потерянные функции, обрезанный `daemon.toml` | открыто |
| [#221](https://github.com/Regsorm/code-index-mcp/issues/221) | 25.12.2026 | Генераторы JavaScript, строка после пустого `#define` и `operator &lt;&lt;` теряются в индексе | открыто |
| [#220](https://github.com/Regsorm/code-index-mcp/issues/220) | 25.12.2026 | Подписи табличных частей, реквизитов и макетов в индексе зависят от формата выгрузки | открыто |
| [#219](https://github.com/Regsorm/code-index-mcp/issues/219) | 25.12.2026 | Ответы инструментов: отрицательные числа и обрезка `search_text` без пометки, совет про выключенный параметр | открыто |
| [#216](https://github.com/Regsorm/code-index-mcp/issues/216) | 24.12.2026 | Пустой поиск или падение воркера, если демон и serve стартуют вместе на новой папке | закрыто |
| [#214](https://github.com/Regsorm/code-index-mcp/issues/214) | 24.12.2026 | Потеря подготовленных правок при неудачной копии, падения на необычных файлах и ещё три случая | закрыто |
| [#213](https://github.com/Regsorm/code-index-mcp/issues/213) | 24.12.2026 | Проект EDT отвечает не так, как выгрузка Конфигуратора: путь подписки и синоним табличной части | закрыто |
| [#212](https://github.com/Regsorm/code-index-mcp/issues/212) | 24.12.2026 | Разбор языков кроме 1С: наследование в C++, импорты, объявления TypeScript и Java | закрыто |
| [#211](https://github.com/Regsorm/code-index-mcp/issues/211) | 24.12.2026 | Ответы инструментов: неверная подсказка на пустой результат, скрытая обрезка, неверная причина | закрыто |
| [#210](https://github.com/Regsorm/code-index-mcp/issues/210) | 24.12.2026 | Аргументы инструментов: чужой, неверный или неизвестный аргумент даёт неверный ответ без предупреждения | закрыто |
| [#209](https://github.com/Regsorm/code-index-mcp/issues/209) | 24.12.2026 | Предложение: перед публикацией сверять ответы собранной программы с прошлым выпуском | закрыто |
| [#203](https://github.com/Regsorm/code-index-mcp/issues/203) | 24.12.2026 | Граф вызовов на проектах не 1С не работает под демоном: get_callers, find_path и get_call_tree всё время отвечают «слой досчитывается» (1.27.0) | закрыто |
| [#202](https://github.com/Regsorm/code-index-mcp/issues/202) | 24.12.2026 | Внешние обработки и отчёты рядом с конфигурацией: модули в индексе есть, а реквизитов, СКД и самих объектов нет, и ответы об этом молчат | закрыто |
| [#199](https://github.com/Regsorm/code-index-mcp/issues/199) | 24.12.2026 | Закрытая форма «Report a vulnerability» выключена, хотя SECURITY.md ведёт на неё | закрыто |
| [#198](https://github.com/Regsorm/code-index-mcp/issues/198) | 24.12.2026 | Нет предела глубины и длины: демон падает на глубоко вложенном файле, code-index-guard занимает 14 секунд на короткой команде (1.26.0) | закрыто |
| [#197](https://github.com/Regsorm/code-index-mcp/issues/197) | 24.12.2026 | Запуск, настройки и развёртывание: пустой индекс в папке build, обрезанный daemon.toml, лишние 40 мс по HTTP на Linux и ещё пять случаев (1.26.0) | закрыто |
| [#196](https://github.com/Regsorm/code-index-mcp/issues/196) | 24.12.2026 | Ответы инструментов: ошибка запроса как «0 совпадений», вечное «слой досчитывается», неверный JSON и ещё шесть неточностей (1.26.0) | закрыто |
| [#195](https://github.com/Regsorm/code-index-mcp/issues/195) | 24.12.2026 | Индекс не следует за файлами и настройками: ready при непрочитанном файле, прежние данные после удаления, enrich без работы (1.26.0) | закрыто |
| [#194](https://github.com/Regsorm/code-index-mcp/issues/194) | 24.12.2026 | Граф вызовов вне BSL: теряются вызовы в JavaScript, Go, C++, Rust, TypeScript, Swift, и мелочи в Java, C#, C, PHP (1.26.0) | закрыто |
| [#193](https://github.com/Regsorm/code-index-mcp/issues/193) | 24.12.2026 | Демон: файл заменили папкой с тем же именем или наоборот, прежние записи остаются в индексе до перезапуска (1.26.0) | закрыто |
| [#192](https://github.com/Regsorm/code-index-mcp/issues/192) | 24.12.2026 | find_references, code_usages: ОбщийМодуль( с переносом строки теряется, а навигационная ссылка и имя типа помечены query (1.26.0) | закрыто |
| [#184](https://github.com/Regsorm/code-index-mcp/issues/184) | 24.12.2026 | search_terms: теряется первая строка комментария, если с неё начинается файл с BOM | закрыто |
| [#183](https://github.com/Regsorm/code-index-mcp/issues/183) | 23.12.2026 | Пустой grep_code: одинаковая подсказка больше килобайта на каждый запрос, часть советов не к месту (1.26.0) | закрыто |
| [#182](https://github.com/Regsorm/code-index-mcp/issues/182) | 23.12.2026 | search_terms: описанная процедура общего модуля стоит ниже служебной без комментария (1.26.0) | закрыто |
| [#181](https://github.com/Regsorm/code-index-mcp/issues/181) | 23.12.2026 | get_function не находит процедуру по полному имени из get_callees и search_terms (1.26.0) | закрыто |
| [#180](https://github.com/Regsorm/code-index-mcp/issues/180) | 23.12.2026 | Вернули файлы после обновления индекса: граф вызовов остаётся неполным, статус ready (1.26.0) | закрыто |
| [#179](https://github.com/Regsorm/code-index-mcp/issues/179) | 23.12.2026 | get_callers и find_path отвечают «вызовов нет», пока надстройка 1С ещё строится (1.26.0) | закрыто |
| [#178](https://github.com/Regsorm/code-index-mcp/issues/178) | 23.12.2026 | search_terms не находит другую форму слова, хотя описание это обещает (1.26.0) | закрыто |
| [#177](https://github.com/Regsorm/code-index-mcp/issues/177) | 23.12.2026 | find_path строит путь через разные функции с одинаковым именем (1.26.0) | закрыто |
| [#176](https://github.com/Regsorm/code-index-mcp/issues/176) | 23.12.2026 | Шесть случаев, где ответ зависит от истории правок или порядка файлов: какое поведение считать верным? (1.26.0) | закрыто |
| [#169](https://github.com/Regsorm/code-index-mcp/issues/169) | 23.12.2026 | posting_map: набор записей в переменной не найден при `registers_without_code_complete: true`, а записи отбираются по файлам, а не по процедурам | закрыто |
| [#167](https://github.com/Regsorm/code-index-mcp/issues/167) | 23.12.2026 | find_references: обращение Документы["Имя"] не находится | закрыто |
| [#164](https://github.com/Regsorm/code-index-mcp/issues/164) | 23.12.2026 | Ещё пять расхождений после правки файлов: вложенная подсистема, макеты, перечень модулей, вид файла, синоним (1.25.0) | закрыто |
| [#163](https://github.com/Regsorm/code-index-mcp/issues/163) | 23.12.2026 | Граф вызовов не следует за правкой другого модуля: голое имя, другой регистр, вызов из формы, обработчик подписки и формы (1.25.0) | закрыто |
| [#162](https://github.com/Regsorm/code-index-mcp/issues/162) | 23.12.2026 | Правка XML объекта стирает связи из других файлов: состав плана обмена, таблицы схем компоновки (1.25.0) | закрыто |
| [#161](https://github.com/Regsorm/code-index-mcp/issues/161) | 23.12.2026 | Один повреждённый DefinedTypes/*.xml останавливает ответы по всей папке, а при полном проходе убирает все подписки (1.25.0) | закрыто |
| [#160](https://github.com/Regsorm/code-index-mcp/issues/160) | 23.12.2026 | Папка, переименованная или созданная целиком, не попадает в данные 1С: нет формы, обработчиков и вызовов (1.25.0) | закрыто |
| [#159](https://github.com/Regsorm/code-index-mcp/issues/159) | 23.12.2026 | После аварийной остановки демона граф вызовов или процедуры остаются неверными, статус ready (1.25.0) | закрыто |
| [#158](https://github.com/Regsorm/code-index-mcp/issues/158) | 23.12.2026 | Описание объекта удалили и вернули: формы, модули и ссылки на объект пропадают до index --force (1.25.0) | закрыто |
| [#156](https://github.com/Regsorm/code-index-mcp/issues/156) | 23.12.2026 | Большой модуль пропадает из индекса, если разбор на загруженной машине не уложился в 10 секунд | закрыто |
| [#153](https://github.com/Regsorm/code-index-mcp/issues/153) | 23.12.2026 | Предложение: учитывать реквизиты адресации задачи в find_references и get_data_links | закрыто |
| [#152](https://github.com/Regsorm/code-index-mcp/issues/152) | 23.12.2026 | get_callees: у ПродолжитьВызов не указан исходный метод, хотя get_callers этот перехват показывает | закрыто |
| [#151](https://github.com/Regsorm/code-index-mcp/issues/151) | 22.12.2026 | get_call_tree: со второго уровня в дерево попадают вызовы одноимённых процедур из других модулей | закрыто |
| [#150](https://github.com/Regsorm/code-index-mcp/issues/150) | 22.12.2026 | get_callers: вызовы через ОбщийМодуль("X") теряются, если в расширении есть код модуля X (1.23.0) | закрыто |
| [#149](https://github.com/Regsorm/code-index-mcp/issues/149) | 22.12.2026 | find_references: `ОбщегоНазначения.ОбщийМодуль("X")` не попадает в code_usages (1.23.0) | закрыто |
| [#145](https://github.com/Regsorm/code-index-mcp/issues/145) | 22.12.2026 | Порядок областей конфигурации зависит от файловой системы, тест `sub_config_roots_skip_dump_content` на Linux иногда падает | закрыто |
| [#143](https://github.com/Regsorm/code-index-mcp/issues/143) | 22.12.2026 | `get_object_structure` не показывает реквизиты адресации задачи | закрыто |
| [#142](https://github.com/Regsorm/code-index-mcp/issues/142) | 22.12.2026 | `find_references`: закомментированное соединение в тексте запроса считается обращением `query` | закрыто |
| [#141](https://github.com/Regsorm/code-index-mcp/issues/141) | 22.12.2026 | `get_object_structure` с `include_xml`: у реквизита, добавленного расширением, нет `type_xml` | закрыто |
| [#140](https://github.com/Regsorm/code-index-mcp/issues/140) | 22.12.2026 | Собственные объекты расширения без тега `ObjectBelonging` записываются как объекты основной конфигурации | закрыто |
| [#139](https://github.com/Regsorm/code-index-mcp/issues/139) | 22.12.2026 | Установщики не сверяют контрольную сумму скачанного архива (1.22.0) | закрыто |
| [#138](https://github.com/Regsorm/code-index-mcp/issues/138) | 22.12.2026 | Неполно разобранный файл даёт ответ, похожий на верный: XML с ошибкой, UTF-16, модуль без «Исключение» (1.22.0) | закрыто |
| [#137](https://github.com/Regsorm/code-index-mcp/issues/137) | 22.12.2026 | EDT: из нескольких проектов в репозитории метаданные собираются только из одного (1.22.0) | закрыто |
| [#136](https://github.com/Regsorm/code-index-mcp/issues/136) | 22.12.2026 | daemon run молча не запускается, если номер из daemon.pid достался другому процессу (1.22.0) | закрыто |
| [#132](https://github.com/Regsorm/code-index-mcp/issues/132) | 21.12.2026 | bsl_sql: предел 8 секунд не прерывает запрос, а занятые потоки останавливают весь serve (1.22.0) | закрыто |
| [#131](https://github.com/Regsorm/code-index-mcp/issues/131) | 21.12.2026 | index --force при работающем демоне теряет файлы, записанные во время прохода (1.22.0) | закрыто |
| [#130](https://github.com/Regsorm/code-index-mcp/issues/130) | 21.12.2026 | Демон молча теряет файлы, которые не смог прочитать: занятый файл, недоступный каталог (1.22.0) | закрыто |
| [#129](https://github.com/Regsorm/code-index-mcp/issues/129) | 21.12.2026 | find_references: usage_kind = query у DataLock.Add, имени формы в переменной и OpenForm с переносом строки (1.22.0, продолжение #121) | закрыто |
| [#128](https://github.com/Regsorm/code-index-mcp/issues/128) | 21.12.2026 | Опечатка в имени: get_role_rights, find_data_path, find_path_bsl и find_path отвечают как «прав / пути нет», без признака «не найдено» (1.21.2) | закрыто |
| [#127](https://github.com/Regsorm/code-index-mcp/issues/127) | 21.12.2026 | get_dcs_schema: в reads попадают поля и псевдонимы вида «Вид.Имя», которых нет в перечне метаданных (1.21.2) | закрыто |
| [#126](https://github.com/Regsorm/code-index-mcp/issues/126) | 21.12.2026 | get_dcs_schema и dcs_query не видят наборы вложенных схем компоновки (nestedSchema), 1.21.2 | закрыто |
| [#123](https://github.com/Regsorm/code-index-mcp/issues/123) | 20.12.2026 | get_object_structure(name_like): на конфигурации с английским кодом поиск по синониму идёт только по русскому (1.21.0) | закрыто |
| [#122](https://github.com/Regsorm/code-index-mcp/issues/122) | 20.12.2026 | data_links: тип значения характеристик ПВХ (Type) не даёт ребра — ссылки ПВХ на справочники не видны (1.21.0) | закрыто |
| [#121](https://github.com/Regsorm/code-index-mcp/issues/121) | 20.12.2026 | find_references: PredefinedValue("Catalog.X.EmptyRef") и OpenForm("Catalog.X.ChoiceForm") помечены usage_kind = query (1.21.0) | закрыто |
| [#120](https://github.com/Regsorm/code-index-mcp/issues/120) | 20.12.2026 | Одноимённые вложенные подсистемы слиты в один объект: состав одной подсистемы приходит как сумма семи (1.21.0) | закрыто |
| [#118](https://github.com/Regsorm/code-index-mcp/issues/118) | 19.12.2026 | Реестр MCP и npm обещают поддержку 1С и 37 инструментов, а пакет ставит сборку без 1С на 25 инструментов (1.20.5) | закрыто |
| [#117](https://github.com/Regsorm/code-index-mcp/issues/117) | 19.12.2026 | .code-index/config.json с меткой BOM: индекс не строится, демон перезапускает папку каждые 5 с, в ошибке нет имени файла (1.20.5) | закрыто |
| [#116](https://github.com/Regsorm/code-index-mcp/issues/116) | 19.12.2026 | Демон: фантомы после смены регистра в имени файла и после переноса каталога с точкой в имени (1.20.5) | закрыто |
| [#115](https://github.com/Regsorm/code-index-mcp/issues/115) | 19.12.2026 | BSL: is_async всегда false - асинхронные методы (Асинх / Async) не отличить от обычных (1.20.5) | закрыто |
| [#114](https://github.com/Regsorm/code-index-mcp/issues/114) | 19.12.2026 | grep_body с path_glob или context_lines: truncated: true, когда совпадений ровно limit (1.20.5) | закрыто |
| [#113](https://github.com/Regsorm/code-index-mcp/issues/113) | 19.12.2026 | Демон: раскрытие нового каталога идёт по junction, а полный проход по ним не ходит - файлы вне корня и 63 копии модуля в индексе (1.20.5) | закрыто |
| [#112](https://github.com/Regsorm/code-index-mcp/issues/112) | 19.12.2026 | Демон: изменения, которых наблюдатель не увидел, не догоняются до перезапуска - окно на старте и всплеск событий (1.20.5) | закрыто |
| [#111](https://github.com/Regsorm/code-index-mcp/issues/111) | 18.12.2026 | Изменённые процедуры и достижимые точки входа по диапазону git одним вызовом (git_changed_functions) | закрыто |
| [#110](https://github.com/Regsorm/code-index-mcp/issues/110) | 18.12.2026 | get_callers / get_call_tree: несуществующее имя и функция без вызовов дают один и тот же пустой ответ | закрыто |
| [#109](https://github.com/Regsorm/code-index-mcp/issues/109) | 18.12.2026 | get_function по методу, перехваченному в расширении (&Вместо/&Around), не сообщает о перехвате | закрыто |
| [#108](https://github.com/Regsorm/code-index-mcp/issues/108) | 18.12.2026 | stdio serve --path: git-слой не включается при git = true в daemon.toml, а подсказка отправляет в daemon.toml | закрыто |
| [#107](https://github.com/Regsorm/code-index-mcp/issues/107) | 18.12.2026 | Повреждённый Form.xml: get_form_handlers отвечает «form not found» или неполным списком с handlers_included: true, ошибка разбора нигде не видна | закрыто |
| [#106](https://github.com/Regsorm/code-index-mcp/issues/106) | 18.12.2026 | stdio-serve: после правки модуля кеш отдаёт прежний ответ, сбросить его демону нечем (1.20.3) | закрыто |
| [#105](https://github.com/Regsorm/code-index-mcp/issues/105) | 17.12.2026 | Лишние копии на горячем пути индексации: замер и готовая правка (на ваше усмотрение) | закрыто |
| [#104](https://github.com/Regsorm/code-index-mcp/issues/104) | 17.12.2026 | daemon reload отвечает reloaded: true, но изменённые настройки уже отслеживаемой папки ([[paths]]) не применяются до перезапуска | закрыто |
| [#103](https://github.com/Regsorm/code-index-mcp/issues/103) | 17.12.2026 | get_data_links / find_references: поле с более чем 30 ссылочными типами сворачивается в *Multiple, и обратная связь теряется без пометки | закрыто |
| [#102](https://github.com/Regsorm/code-index-mcp/issues/102) | 17.12.2026 | get_callers: вызов по имени из строки (фоновое задание, обработчик обновления) не попадает в вызывающих, а непустой ответ не предупреждает об этом (1.20.0) | закрыто |
| [#101](https://github.com/Regsorm/code-index-mcp/issues/101) | 16.12.2026 | Удаление файла не подхватывается: вызовы из удалённого модуля и удалённый объект остаются в ответах (1.20.0) | закрыто |
| [#100](https://github.com/Regsorm/code-index-mcp/issues/100) | 16.12.2026 | get_callers: вызов, написанный в другом регистре, чем определение, не попадает в вызывающих (ALPHA.RUN() для Alpha.Run) | закрыто |
| [#99](https://github.com/Regsorm/code-index-mcp/issues/99) | 16.12.2026 | get_form_handlers и form_binding в get_callers: на конфигурации с английским кодом события формы отдаются по-русски (OnChange → ПриИзменении) (1.20.0) | закрыто |
| [#98](https://github.com/Regsorm/code-index-mcp/issues/98) | 16.12.2026 | get_object_structure: у табличной части нет подписи - ни synonym, ни synonyms_xml (1.20.0) | закрыто |
| [#97](https://github.com/Regsorm/code-index-mcp/issues/97) | 16.12.2026 | get_callers: подсказка ambiguous_name не называет callee_path_glob (1.20.0) | закрыто |
| [#96](https://github.com/Regsorm/code-index-mcp/issues/96) | 16.12.2026 | get_event_subscriptions: source_not_found не приходит, если не совпал ни один набор типов - для опечатки ответ complete: true и 0 подписок (1.20.0) | закрыто |
| [#95](https://github.com/Regsorm/code-index-mcp/issues/95) | 16.12.2026 | get_object_structure: на конфигурации с английским кодом синонимы и типы отдаются по-русски (CatalogRef.Units -&gt; СправочникСсылка.Units) (1.19.16) | закрыто |
| [#94](https://github.com/Regsorm/code-index-mcp/issues/94) | 16.12.2026 | Ложный daemon_offline: отдельный вызов получает «демон не доступен», хотя демон работает (1.19.15) | закрыто |
| [#93](https://github.com/Regsorm/code-index-mcp/issues/93) | 16.12.2026 | list_files: ключи path_glob и path от соседних инструментов не понимаются, а ответ - 500 файлов на 118 КБ, где unknown_params до агента не доходит (1.19.15) | закрыто |
| [#92](https://github.com/Regsorm/code-index-mcp/issues/92) | 16.12.2026 | get_callers: строки form_binding идут мимо limit и total - с limit: 3 приходит 4 строки (1.19.15) | закрыто |
| [#91](https://github.com/Regsorm/code-index-mcp/issues/91) | 16.12.2026 | get_event_subscriptions: для несуществующего объекта ответ complete: true с подписками на весь вид и без предупреждения (1.19.15) | закрыто |
| [#90](https://github.com/Regsorm/code-index-mcp/issues/90) | 16.12.2026 | get_callers: нет отбора по модулю вызываемого метода - на распространённых именах сотни лишних строк, хотя граф знает адрес (1.19.15) | закрыто |
| [#89](https://github.com/Regsorm/code-index-mcp/issues/89) | 16.12.2026 | get_event_subscriptions: на конфигурации с английским кодом события отдаются по-русски (FillCheckProcessing -&gt; ОбработкаПроверкиЗаполнения) (1.19.15) | закрыто |
| [#88](https://github.com/Regsorm/code-index-mcp/issues/88) | 16.12.2026 | get_callers: вызовы через переменную модуля теряются в трёх случаях - присвоение внутри If после Undefined, локальная обёртка CommonModule, модуль в параметре (1.19.15) | закрыто |
| [#87](https://github.com/Regsorm/code-index-mcp/issues/87) | 10.12.2026 | extract_code_usages: квадратичное время, когда вызовы с ветками #If стоят в отдельных внешних блоках | закрыто |
| [#86](https://github.com/Regsorm/code-index-mcp/issues/86) | 10.12.2026 | ref_type: псевдоним из кода, которого нет в развёртке препроцессора, скрывает ссылку на тип табличной части | закрыто |
| [#85](https://github.com/Regsorm/code-index-mcp/issues/85) | 09.12.2026 | grep_code: предфильтр кандидатов по триграммам - точное имя за десятки миллисекунд вместо секунд | закрыто |
| [#84](https://github.com/Regsorm/code-index-mcp/issues/84) | 09.12.2026 | Псевдоним запроса в #75: текст, собранный несколькими инструкциями | закрыто |
| [#83](https://github.com/Regsorm/code-index-mcp/issues/83) | 08.12.2026 | Добавить AleChief в CONTRIBUTORS.md | закрыто |
| [#77](https://github.com/Regsorm/code-index-mcp/issues/77) | 08.12.2026 | serve: get_callers, get_call_tree и find_path из кеша не обновляются после правки модуля вызываемой процедуры | закрыто |
| [#76](https://github.com/Regsorm/code-index-mcp/issues/76) | 08.12.2026 | Форма расширения в общем дереве: одна строка на форму основы и расширения, обработчики одной из них теряются | закрыто |
| [#73](https://github.com/Regsorm/code-index-mcp/issues/73) | 07.12.2026 | CI: `cargo deny` падает на RUSTSEC-2026-0649 и RUSTSEC-2026-0650 в `serde_json` 1.0.151 | закрыто |
| [#71](https://github.com/Regsorm/code-index-mcp/issues/71) | 05.12.2026 | Разбор пути по сегменту в любом месте: проект EDT в каталоге `Forms` или `Commands` теряет модули объектов; объекты `Forms`, `CommonForms`, `Ext` разбираются как служебные папки (1.19.11) | закрыто |
| [#70](https://github.com/Regsorm/code-index-mcp/issues/70) | 05.12.2026 | Демон: правка вызываемого модуля не перерешает прямые вызовы из других файлов - граф расходится с полным индексом до `index --force` (1.19.11) | закрыто |
| [#69](https://github.com/Regsorm/code-index-mcp/issues/69) | 05.12.2026 | Под нагрузкой лёгкий запрос ждёт тяжёлые поиски той же базы до таймаута (1.19.10) | закрыто |
| [#67](https://github.com/Regsorm/code-index-mcp/issues/67) | 04.12.2026 | Граф вызовов: метод у результата выражения (`Запрос.Выполнить().Выбрать()`) адресуется чужой процедуре с тем же именем (1.19.10) | закрыто |

### PR

| № | Дата | Заголовок | Состояние |
|---|---|---|---|
| [#229](https://github.com/Regsorm/code-index-mcp/pull/229) | 25.12.2026 | fix(hook): образец поиска не путается с путём | открыто |
| [#228](https://github.com/Regsorm/code-index-mcp/pull/228) | 25.12.2026 | fix(daemon): неудачная запись не выдаётся за готовую папку | открыто |
| [#227](https://github.com/Regsorm/code-index-mcp/pull/227) | 25.12.2026 | fix(parser): генераторы JavaScript, строка после пустого #define и operator &lt;&lt; | открыто |
| [#226](https://github.com/Regsorm/code-index-mcp/pull/226) | 25.12.2026 | fix(bsl): подписи частей, реквизитов и макетов одинаковы для обоих форматов выгрузки | открыто |
| [#225](https://github.com/Regsorm/code-index-mcp/pull/225) | 25.12.2026 | fix(mcp): search_text говорит, что показал не всё, описания без выключенного параметра | открыто |
| [#224](https://github.com/Regsorm/code-index-mcp/pull/224) | 25.12.2026 | fix(mcp): отрицательное число в параметре - отказ, а не тихая замена | открыто |
| [#218](https://github.com/Regsorm/code-index-mcp/pull/218) | 25.12.2026 | fix(storage): complete a schema that serve has not finished creating | закрыто |
| [#217](https://github.com/Regsorm/code-index-mcp/pull/217) | 25.12.2026 | fix: keep other worktrees on a failed copy, limit huge files and deep schemas | закрыто |
| [#215](https://github.com/Regsorm/code-index-mcp/pull/215) | 24.12.2026 | feat(ci): сверка ответов собранной программы с прошлым выпуском до публикации | закрыто |
| [#208](https://github.com/Regsorm/code-index-mcp/pull/208) | 24.12.2026 | fix(parser): вызовы в JavaScript, Go, C++, Rust, TypeScript, Swift и предел вложенности (#194, #198) | закрыто |
| [#207](https://github.com/Regsorm/code-index-mcp/pull/207) | 24.12.2026 | fix: запуск, настройки и хук code-index-guard, семь исправлений (#197, #198) | закрыто |
| [#206](https://github.com/Regsorm/code-index-mcp/pull/206) | 24.12.2026 | fix: прежние данные уходят из индекса после удаления и правки файлов (#195) | закрыто |
| [#205](https://github.com/Regsorm/code-index-mcp/pull/205) | 24.12.2026 | fix(tools): семь неточностей в ответах инструментов (#196) | закрыто |
| [#204](https://github.com/Regsorm/code-index-mcp/pull/204) | 24.12.2026 | fix(daemon): finish the extras stage for languages without extras | закрыто |
| [#201](https://github.com/Regsorm/code-index-mcp/pull/201) | 24.12.2026 | fix(bsl): объект двух проектов EDT после правки в основе собирается из обоих | закрыто |
| [#200](https://github.com/Regsorm/code-index-mcp/pull/200) | 24.12.2026 | fix(bsl): файлы вне проектов EDT не меняют модули, права и макеты проекта | закрыто |
| [#191](https://github.com/Regsorm/code-index-mcp/pull/191) | 24.12.2026 | fix(bsl): новый файл макета EDT не теряет схему из-за удаления прежнего | закрыто |
| [#190](https://github.com/Regsorm/code-index-mcp/pull/190) | 24.12.2026 | fix(bsl): повтор обработчика в модуле формы EDT не лишает его адреса | закрыто |
| [#189](https://github.com/Regsorm/code-index-mcp/pull/189) | 24.12.2026 | fix(bsl): схема общего макета EDT следует за содержимым | закрыто |
| [#188](https://github.com/Regsorm/code-index-mcp/pull/188) | 24.12.2026 | fix(bsl): вызов общего модуля без экспорта из формы не ведёт в модуль объекта | закрыто |
| [#187](https://github.com/Regsorm/code-index-mcp/pull/187) | 24.12.2026 | fix(bsl): профиль объекта с `_` в имени не считает обращения к соседу | закрыто |
| [#186](https://github.com/Regsorm/code-index-mcp/pull/186) | 24.12.2026 | fix(mcp): accept the full names other tools return in get_function | закрыто |
| [#185](https://github.com/Regsorm/code-index-mcp/pull/185) | 24.12.2026 | fix(bsl-extension): rebuild the layer when files return to their earlier state | закрыто |
| [#175](https://github.com/Regsorm/code-index-mcp/pull/175) | 23.12.2026 | fix(bsl): сверка описи ведёт строки модулей так же, как правка XML | закрыто |
| [#174](https://github.com/Regsorm/code-index-mcp/pull/174) | 23.12.2026 | fix(watcher): запоздалое удаление со старым путём не убирает из индекса живой файл | закрыто |
| [#173](https://github.com/Regsorm/code-index-mcp/pull/173) | 23.12.2026 | fix(bsl): вернувшийся Configuration.mdo восстанавливает данные проекта EDT | закрыто |
| [#172](https://github.com/Regsorm/code-index-mcp/pull/172) | 23.12.2026 | fix(bsl): posting_map отмечает записи из процедур, до которых проведение не доходит (#169) | закрыто |
| [#171](https://github.com/Regsorm/code-index-mcp/pull/171) | 23.12.2026 | feat(bsl): обращение к менеджеру по имени в скобках попадает в find_references (#167) | закрыто |
| [#168](https://github.com/Regsorm/code-index-mcp/pull/168) | 23.12.2026 | fix(daemon): надстройка получает файлы папки, пришедшей одним событием (#160) | закрыто |
| [#166](https://github.com/Regsorm/code-index-mcp/pull/166) | 23.12.2026 | fix(bsl): правка XML объекта не стирает связи из других файлов (#162) | закрыто |
| [#165](https://github.com/Regsorm/code-index-mcp/pull/165) | 23.12.2026 | docs(contributors): уточнить строку AleChief | закрыто |
| [#157](https://github.com/Regsorm/code-index-mcp/pull/157) | 23.12.2026 | fix(bsl): get_callees называет метод, который вызывает ПродолжитьВызов (#152) | закрыто |
| [#155](https://github.com/Regsorm/code-index-mcp/pull/155) | 23.12.2026 | fix(mcp): get_call_tree различает одноимённые процедуры разных модулей (#151) | закрыто |
| [#154](https://github.com/Regsorm/code-index-mcp/pull/154) | 23.12.2026 | fix(bsl): вызовы через ОбщийМодуль("X"), когда у модуля есть код в расширении (#150) | закрыто |
| [#148](https://github.com/Regsorm/code-index-mcp/pull/148) | 22.12.2026 | feat(bsl): реквизиты адресации задачи в get_object_structure (#143) | закрыто |
| [#147](https://github.com/Regsorm/code-index-mcp/pull/147) | 22.12.2026 | fix(bsl): подсказка похожих имён сравнивает _ буквально | закрыто |
| [#146](https://github.com/Regsorm/code-index-mcp/pull/146) | 22.12.2026 | fix(bsl): закомментированная часть запроса не считается обращением (#142) | закрыто |
| [#135](https://github.com/Regsorm/code-index-mcp/pull/135) | 22.12.2026 | fix(index): инкремент находит расширения на любой глубине | закрыто |
| [#134](https://github.com/Regsorm/code-index-mcp/pull/134) | 22.12.2026 | fix(bsl): перехваты и регламентные задания у основы в подкаталоге | закрыто |
| [#133](https://github.com/Regsorm/code-index-mcp/pull/133) | 22.12.2026 | fix(mcp): пустой ответ на ошибку в адресе отличим от содержательного | закрыто |
| [#125](https://github.com/Regsorm/code-index-mcp/pull/125) | 21.12.2026 | fix(bsl): find_references показывает ссылки на члены объекта | закрыто |
| [#124](https://github.com/Regsorm/code-index-mcp/pull/124) | 21.12.2026 | feat(bsl): find_data_path — путь через определяемый тип по параметру through_defined_types | закрыто |
| [#82](https://github.com/Regsorm/code-index-mcp/pull/82) | 08.12.2026 | perf(storage): grep_code и grep_text распаковывают содержимое параллельно | закрыто |
| [#78](https://github.com/Regsorm/code-index-mcp/pull/78) | 08.12.2026 | fix(bsl): модуль сервиса или бота с именем Forms не читается как модуль формы - и в выгрузке под src/&lt;каталог&gt; | закрыто |
| [#75](https://github.com/Regsorm/code-index-mcp/pull/75) | 08.12.2026 | fix(bsl): подписка расширения, повторённая директива, типы в ref_type (версия данных 16) | закрыто |
| [#74](https://github.com/Regsorm/code-index-mcp/pull/74) | 08.12.2026 | fix(get_data_links): счётчики по видам связи на глубине 1 считаются по всему набору | закрыто |
| [#72](https://github.com/Regsorm/code-index-mcp/pull/72) | 05.12.2026 | fix(bsl): вызов модуля менеджера через фабрику ОбщийМодуль получает адрес в графе вызовов | закрыто |
| [#68](https://github.com/Regsorm/code-index-mcp/pull/68) | 05.12.2026 | fix(mcp): служебные проверки состояния индекса не ждут занятый пул | закрыто |
| [#66](https://github.com/Regsorm/code-index-mcp/pull/66) | 04.12.2026 | fix(search): точное имя первым в search_function и search_class | закрыто |
| [#65](https://github.com/Regsorm/code-index-mcp/pull/65) | 04.12.2026 | fix(copy): git без унаследованных GIT_DIR и соседних переменных - в code-index-copy и в тестах | закрыто |
| [#62](https://github.com/Regsorm/code-index-mcp/pull/62) | 02.12.2026 | fix(bsl): вызов общего модуля через переменную получает адрес в графе вызовов | закрыто |
| [#61](https://github.com/Regsorm/code-index-mcp/pull/61) | 02.12.2026 | fix(bsl): обработчики платформы в выгрузке EDT и в общих формах (доделки #42, #45, #51) | закрыто |
| [#60](https://github.com/Regsorm/code-index-mcp/pull/60) | 01.12.2026 | fix(bsl): регистр и русские имена в get_role_rights, get_form_handlers, get_event_subscriptions | закрыто |
| [#59](https://github.com/Regsorm/code-index-mcp/pull/59) | 01.12.2026 | fix(bsl): множественная форма типа, признак «объекта нет в перечне», литералы в bsl_sql | закрыто |
| [#58](https://github.com/Regsorm/code-index-mcp/pull/58) | 01.12.2026 | fix(search): метка BOM в поиске и чтении, признак перехвата в выдаче, переменные в find_symbol | закрыто |
| [#57](https://github.com/Regsorm/code-index-mcp/pull/57) | 01.12.2026 | test(bsl): нейтральное имя метода в примере аннотации | закрыто |
| [#56](https://github.com/Regsorm/code-index-mcp/pull/56) | 01.12.2026 | fix(get_event_subscriptions): limit в подсказке следующей страницы, общий page_window | закрыто |
| [#55](https://github.com/Regsorm/code-index-mcp/pull/55) | 01.12.2026 | fix(posting_map): флаг Записывать рядом с прямой записью не вытесняет записи из ответа | закрыто |
| [#53](https://github.com/Regsorm/code-index-mcp/pull/53) | 01.12.2026 | fix(get_data_links): листание до конца и limit на странице | закрыто |
| [#52](https://github.com/Regsorm/code-index-mcp/pull/52) | 01.12.2026 | fix(posting_map): Загрузить и флаг Записывать = Истина - запись движений | закрыто |
| [#51](https://github.com/Regsorm/code-index-mcp/pull/51) | 01.12.2026 | fix(search): поиск по имени без учёта регистра находит все определения | закрыто |
| [#50](https://github.com/Regsorm/code-index-mcp/pull/50) | 01.12.2026 | fix(bsl): форма с именем Form не раздваивается и не теряет модуль | закрыто |
| [#45](https://github.com/Regsorm/code-index-mcp/pull/45) | 30.11.2026 | fix(bsl): соседние строковые литералы и аннотации перед методом | закрыто |
| [#44](https://github.com/Regsorm/code-index-mcp/pull/44) | 30.11.2026 | fix(bsl): английский вариант языка в графе вызовов и словарях | закрыто |
| [#43](https://github.com/Regsorm/code-index-mcp/pull/43) | 30.11.2026 | fix(bsl): английский вариант языка в posting_map, макетах и функциях платформы | закрыто |
| [#42](https://github.com/Regsorm/code-index-mcp/pull/42) | 30.11.2026 | fix(bsl): обработчики платформы по справке и маркеры расширения в строках | закрыто |
| [#41](https://github.com/Regsorm/code-index-mcp/pull/41) | 29.11.2026 | fix(bsl): query_call_sites находит вызовы методов платформы и считает кандидатов | закрыто |
| [#40](https://github.com/Regsorm/code-index-mcp/pull/40) | 29.11.2026 | feat(mcp): readOnlyHint у всех инструментов | закрыто |

## mcp-1c

### Issue

| № | Дата | Заголовок | Состояние |
|---|---|---|---|
| [#172](https://github.com/feenlace/mcp-1c/issues/172) | 26.12.2026 | metadata_summary не читает внешние обработки, Bot без перевода и английский отказ на лишний параметр | закрыто |
| [#159](https://github.com/feenlace/mcp-1c/issues/159) | 25.12.2026 | Часть сведений из выгрузки пропадает из ответа без пометки | закрыто |
| [#157](https://github.com/feenlace/mcp-1c/issues/157) | 25.12.2026 | Формы и метаданные: в ответе не хватает сведений, которые есть в выгрузке | закрыто |
| [#156](https://github.com/feenlace/mcp-1c/issues/156) | 25.12.2026 | Отказы называют не ту причину или не говорят, что исправить | закрыто |
| [#155](https://github.com/feenlace/mcp-1c/issues/155) | 25.12.2026 | execute_query и get_event_log: даты в массиве, амперсанд в имени параметра, комментарий перед запросом, порядок дат | закрыто |
| [#154](https://github.com/feenlace/mcp-1c/issues/154) | 25.12.2026 | Имена параметров и объектов: опечатка, пропуск или другая запись дают неверный ответ или непонятный отказ | закрыто |
| [#153](https://github.com/feenlace/mcp-1c/issues/153) | 25.12.2026 | Предложение: перед выпуском сверять ответы собранной программы с прошлым выпуском | закрыто |
| [#152](https://github.com/feenlace/mcp-1c/issues/152) | 25.12.2026 | Обрезанный файл индекса завершает весь сервер, и перезапуск не помогает | закрыто |
| [#151](https://github.com/feenlace/mcp-1c/issues/151) | 25.12.2026 | search_code: правка файла во время первой сборки индекса отключает поиск на минуту | закрыто |
| [#150](https://github.com/feenlace/mcp-1c/issues/150) | 25.12.2026 | Имя подсистемы из analyze_subsystems не принимают другие инструменты | закрыто |
| [#143](https://github.com/feenlace/mcp-1c/issues/143) | 23.12.2026 | Предложение: metadata_summary - подсказать имя объекта, если передан его синоним | закрыто |
| [#142](https://github.com/feenlace/mcp-1c/issues/142) | 23.12.2026 | Состав подсистемы в metadata_summary и get_object_structure возвращается целиком, без страниц | закрыто |
| [#141](https://github.com/feenlace/mcp-1c/issues/141) | 23.12.2026 | Промпты ведут к инструментам, которые без базы отказывают, и обещают полное дерево вместо сводки | закрыто |
| [#140](https://github.com/feenlace/mcp-1c/issues/140) | 23.12.2026 | search_code: длинная строка рядом с совпадением выводится целиком, один результат занимает сотни тысяч символов | закрыто |
| [#139](https://github.com/feenlace/mcp-1c/issues/139) | 23.12.2026 | search_code smart: показана строка, где искомого слова нет (Код совпадает с Кодировка) | закрыто |
| [#138](https://github.com/feenlace/mcp-1c/issues/138) | 23.12.2026 | В режиме «Только выгрузка» отказ get_object_structure и get_metadata_tree не называет metadata_summary | закрыто |
| [#137](https://github.com/feenlace/mcp-1c/issues/137) | 23.12.2026 | get_form_structure: без form_name по выгрузке берётся первая форма по алфавиту, а не основная | закрыто |
| [#136](https://github.com/feenlace/mcp-1c/issues/136) | 23.12.2026 | search_code: незнакомый аргумент молча отбрасывается, и поиск идёт без отбора | закрыто |
| [#130](https://github.com/feenlace/mcp-1c/issues/130) | 23.12.2026 | Windows: --reindex завершается ошибкой, если рядом убираются старые поколения; TestServeClaim_…Reindex… изредка падает | закрыто |
| [#123](https://github.com/feenlace/mcp-1c/issues/123) | 22.12.2026 | analyze_subsystems containing: одноимённые вложенные подсистемы сливаются, число подсистем неверно | закрыто |
| [#122](https://github.com/feenlace/mcp-1c/issues/122) | 22.12.2026 | search_code: несуществующий `path` даёт обычное «Ничего не найдено» | закрыто |
| [#121](https://github.com/feenlace/mcp-1c/issues/121) | 22.12.2026 | `search_code` в режиме `regex`: `\b` и `\w` не работают с кириллицей, справка об этом не говорит | закрыто |
| [#120](https://github.com/feenlace/mcp-1c/issues/120) | 22.12.2026 | Инструменты по метаданным не учитывают расширения внутри `--dump` и не сообщают об этом | закрыто |
| [#119](https://github.com/feenlace/mcp-1c/issues/119) | 21.12.2026 | Предложение: bsl_syntax_help - добавить частые функции глобального контекста | закрыто |
| [#118](https://github.com/feenlace/mcp-1c/issues/118) | 21.12.2026 | Предложение: metadata_summary - шаблоны URL HTTP-сервиса и операции веб-сервиса | закрыто |
| [#117](https://github.com/feenlace/mcp-1c/issues/117) | 21.12.2026 | analyze_subsystems containing: опечатка в имени неотличима от объекта вне подсистем | закрыто |
| [#116](https://github.com/feenlace/mcp-1c/issues/116) | 21.12.2026 | metadata_summary: состав плана обмена не выводится, и предупреждения об этом нет | закрыто |
| [#115](https://github.com/feenlace/mcp-1c/issues/115) | 21.12.2026 | get_form_structure: в ответе нет реквизитов формы | закрыто |
| [#113](https://github.com/feenlace/mcp-1c/issues/113) | 20.12.2026 | search_code: при усечении по limit=500 остаток выдачи получить нельзя — нет продолжения и фильтра по объекту | закрыто |
| [#112](https://github.com/feenlace/mcp-1c/issues/112) | 19.12.2026 | get_object_structure: стандартные реквизиты (Ссылка, Код, Наименование, Номер, Дата, Проведён) не выводятся | закрыто |
| [#111](https://github.com/feenlace/mcp-1c/issues/111) | 19.12.2026 | count_records: опечатка в имени объекта даёт отказ «count supports Catalog and Document metadata objects only» | закрыто |
| [#110](https://github.com/feenlace/mcp-1c/issues/110) | 19.12.2026 | get_event_log: без start_date журнал читается только за последние 7 дней, а усечение по limit в ответе не видно | закрыто |
| [#109](https://github.com/feenlace/mcp-1c/issues/109) | 19.12.2026 | execute_query: limit не ограничивает сам запрос — 1С выполняет его целиком и только потом берёт первые строки | закрыто |
| [#108](https://github.com/feenlace/mcp-1c/issues/108) | 19.12.2026 | execute_query: перевод строки в значении ломает таблицу ответа, большие числа теряют точность | закрыто |
| [#107](https://github.com/feenlace/mcp-1c/issues/107) | 19.12.2026 | execute_query и count_records: ссылку нельзя передать параметром и нельзя узнать её UUID; строка вместо ссылки молча даёт «Нет данных» | закрыто |
| [#106](https://github.com/feenlace/mcp-1c/issues/106) | 18.12.2026 | image_grid / register_schema: одна ошибка «select distinct relative ... paths» на разные причины, правило путей не описано | закрыто |
| [#105](https://github.com/feenlace/mcp-1c/issues/105) | 17.12.2026 | Предложение: search_code — найти метод, в котором есть все заданные приметы | закрыто |
| [#104](https://github.com/feenlace/mcp-1c/issues/104) | 17.12.2026 | Предложение: предопределённые элементы в metadata_summary (режим выгрузки, без базы) | закрыто |
| [#103](https://github.com/feenlace/mcp-1c/issues/103) | 17.12.2026 | bsl_syntax_help: три функции, которых нет в платформе, и шесть неверных имён (Movements вместо RegisterRecords, FileCopy вместо CopyFile) | закрыто |
| [#102](https://github.com/feenlace/mcp-1c/issues/102) | 16.12.2026 | search_code: до фоновой сверки (до минуты после правки) поиск по индексу отвечает «Ничего не найдено» про новый код без пометки, а regex в тот же момент его находит | закрыто |
| [#101](https://github.com/feenlace/mcp-1c/issues/101) | 16.12.2026 | Без --base инструменты базы видны агенту и отказывают: 73 отказа в 44 сеансах из 132 на ERP WE | закрыто |
| [#100](https://github.com/feenlace/mcp-1c/issues/100) | 16.12.2026 | find_event_subscriptions: одна подписка с источником cfg:DocumentJournalManager прерывает ответ для любого объекта | закрыто |
| [#99](https://github.com/feenlace/mcp-1c/issues/99) | 16.12.2026 | search_code: на конфигурации с английским кодом ключи модулей с русскими видами (БизнесПроцесс.Job.Форма.BusinessProcessForm.МодульФормы) | закрыто |
| [#98](https://github.com/feenlace/mcp-1c/issues/98) | 14.12.2026 | Тексты отказов называют --base источником адреса, даже когда адрес взят из MCP_1C_BASE_URL, по умолчанию или подключение идёт через EPF | закрыто |
| [#97](https://github.com/feenlace/mcp-1c/issues/97) | 14.12.2026 | search_code, пока индекс открывается после запуска, отказывает «search index is building» без срока и без ожидания | закрыто |
| [#95](https://github.com/feenlace/mcp-1c/issues/95) | 13.12.2026 | Предложение: инструмент для подписок на события | закрыто |
| [#94](https://github.com/feenlace/mcp-1c/issues/94) | 13.12.2026 | При каждом запуске сервер заново читает всю выгрузку, хотя индекс уже готов | закрыто |
| [#93](https://github.com/feenlace/mcp-1c/issues/93) | 11.12.2026 | Сервер выходит с кодом 1 и пишет «server is closing: EOF», если stdin закрыт раньше, чем сервер записал ответ или уведомление (go-sdk v1.4.0) | закрыто |
| [#89](https://github.com/feenlace/mcp-1c/issues/89) | 11.12.2026 | Плоский кэш с 11 и больше шардами дообновляется не в те шарды: модуль задваивается в smart-поиске, удалённый остаётся в индексе | закрыто |
| [#86](https://github.com/feenlace/mcp-1c/issues/86) | 10.12.2026 | Дообновлять поколение индекса вместо полной сборки при reload_dump и при запуске после повторной выгрузки | закрыто |
| [#85](https://github.com/feenlace/mcp-1c/issues/85) | 09.12.2026 | search_code не замечает, что выгрузка изменилась после запуска: новый модуль не находится, smart ищет по старому тексту, ответ об этом молчит | закрыто |
| [#84](https://github.com/feenlace/mcp-1c/issues/84) | 06.12.2026 | go test ./... оставляет в кэше пользователя 81 каталог индекса за прогон и не убирает их | закрыто |
| [#81](https://github.com/feenlace/mcp-1c/issues/81) | 06.12.2026 | metadata_summary: объект и подсистема по имени не выбираются в трёх случаях - регистр, одинаковые короткие имена подсистем, файл Ext с именем объекта | закрыто |
| [#79](https://github.com/feenlace/mcp-1c/issues/79) | 06.12.2026 | metadata_summary: формы, макеты, движения документа и источник подписки уходят в предупреждения | закрыто |
| [#78](https://github.com/feenlace/mcp-1c/issues/78) | 06.12.2026 | go test ./... на Windows: 44 теста падают на чистом main, четыре причины | закрыто |
| [#76](https://github.com/feenlace/mcp-1c/issues/76) | 06.12.2026 | Windows: --reindex не сбрасывает поколение индекса, если в его каталоге открыт чужой дескриптор; TestServeClaim_ReindexPublishesAnAlreadyClaimedGeneration нестабилен | закрыто |
| [#75](https://github.com/feenlace/mcp-1c/issues/75) | 06.12.2026 | get_form_structure, get_object_structure, get_storage_structure: вид объекта принимается только английским единственным | закрыто |
| [#66](https://github.com/feenlace/mcp-1c/issues/66) | 05.12.2026 | Целочисленный аргумент 7.0 отвергается с сообщением «должен быть: число, а получено: число» | закрыто |
| [#65](https://github.com/feenlace/mcp-1c/issues/65) | 05.12.2026 | search_code: синонимы Макс/Max, Лев/Left, Мин/Min не работают - русское имя не находит английский вызов | закрыто |
| [#64](https://github.com/feenlace/mcp-1c/issues/64) | 05.12.2026 | metadata_summary: измерения и ресурсы регистров, значения перечислений, тип константы и TypeSet в сводке объекта | закрыто |

### PR

| № | Дата | Заголовок | Состояние |
|---|---|---|---|
| [#171](https://github.com/feenlace/mcp-1c/pull/171) | 25.12.2026 | Report the schedule of a scheduled job in metadata_summary | закрыто |
| [#170](https://github.com/feenlace/mcp-1c/pull/170) | 25.12.2026 | Fix two tests that stop a release on Linux | закрыто |
| [#169](https://github.com/feenlace/mcp-1c/pull/169) | 25.12.2026 | List addressing attributes, accounting flags, journal columns and recalculations in metadata_summary | закрыто |
| [#168](https://github.com/feenlace/mcp-1c/pull/168) | 25.12.2026 | execute_query: refuse parameter names 1C cannot take and accept comments above the query | закрыто |
| [#167](https://github.com/feenlace/mcp-1c/pull/167) | 25.12.2026 | execute_query: convert ISO dates inside query parameter lists | закрыто |
| [#166](https://github.com/feenlace/mcp-1c/pull/166) | 25.12.2026 | Compare argument names of the XML and local file tools exactly | закрыто |
| [#165](https://github.com/feenlace/mcp-1c/pull/165) | 25.12.2026 | get_form_structure: show every action of a form command | закрыто |
| [#164](https://github.com/feenlace/mcp-1c/pull/164) | 25.12.2026 | Explain a missing form apart from a missing object | закрыто |
| [#163](https://github.com/feenlace/mcp-1c/pull/163) | 25.12.2026 | Build the index from scratch when its files are truncated or damaged | закрыто |
| [#162](https://github.com/feenlace/mcp-1c/pull/162) | 25.12.2026 | Accept calls without arguments in get_event_log and form_patterns | закрыто |
| [#161](https://github.com/feenlace/mcp-1c/pull/161) | 25.12.2026 | Retry an interrupted first index build after seconds | закрыто |
| [#160](https://github.com/feenlace/mcp-1c/pull/160) | 25.12.2026 | Compare every tool's answers with the previous release before publishing | закрыто |
| [#158](https://github.com/feenlace/mcp-1c/pull/158) | 25.12.2026 | Accept the subsystem name analyze_subsystems prints | закрыто |
| [#149](https://github.com/feenlace/mcp-1c/pull/149) | 24.12.2026 | get_form_structure: do not show a part of a name when Form.xml is cut short | закрыто |
| [#148](https://github.com/feenlace/mcp-1c/pull/148) | 24.12.2026 | Point prompts at tools that work without a 1C base | закрыто |
| [#147](https://github.com/feenlace/mcp-1c/pull/147) | 24.12.2026 | Show the line with the whole word in smart search | закрыто |
| [#146](https://github.com/feenlace/mcp-1c/pull/146) | 24.12.2026 | Name the dump alternative when a tool refuses without a 1C connection | закрыто |
| [#145](https://github.com/feenlace/mcp-1c/pull/145) | 24.12.2026 | Refuse unknown arguments in search_code | закрыто |
| [#144](https://github.com/feenlace/mcp-1c/pull/144) | 24.12.2026 | Limit the length of context lines in search_code | закрыто |
| [#135](https://github.com/feenlace/mcp-1c/pull/135) | 23.12.2026 | search_code: find й and ё when the query spells them as two characters | закрыто |
| [#134](https://github.com/feenlace/mcp-1c/pull/134) | 23.12.2026 | get_form_structure: show the events of extended tooltips | закрыто |
| [#133](https://github.com/feenlace/mcp-1c/pull/133) | 23.12.2026 | metadata_summary: return the composition of a common attribute | закрыто |
| [#132](https://github.com/feenlace/mcp-1c/pull/132) | 23.12.2026 | metadata_summary: list sequence documents and functional options parameter composition | закрыто |
| [#131](https://github.com/feenlace/mcp-1c/pull/131) | 23.12.2026 | Make the test suite pass on Windows | закрыто |
| [#129](https://github.com/feenlace/mcp-1c/pull/129) | 23.12.2026 | find_event_subscriptions: report the missing base configuration for an extension dump | закрыто |
| [#128](https://github.com/feenlace/mcp-1c/pull/128) | 23.12.2026 | Compare only the owner and the permissions of Windows settings files | закрыто |
| [#127](https://github.com/feenlace/mcp-1c/pull/127) | 23.12.2026 | Keep the user as the owner of settings files created by an elevated process | закрыто |
| [#126](https://github.com/feenlace/mcp-1c/pull/126) | 23.12.2026 | search_code: report filters that select no modules | закрыто |
| [#125](https://github.com/feenlace/mcp-1c/pull/125) | 23.12.2026 | get_form_structure: list columns the form adds to tables | закрыто |
| [#124](https://github.com/feenlace/mcp-1c/pull/124) | 23.12.2026 | find_event_subscriptions: support constants, recalculations and manager sources | закрыто |
| [#114](https://github.com/feenlace/mcp-1c/pull/114) | 21.12.2026 | find_event_subscriptions: сопоставлять подписки с источником-менеджером объекта | закрыто |
| [#96](https://github.com/feenlace/mcp-1c/pull/96) | 14.12.2026 | docs: необязательный шаг 6 с правилами для агента | закрыто |
| [#92](https://github.com/feenlace/mcp-1c/pull/92) | 11.12.2026 | test(dump): проверка ограждения плоского дообновления не принимает служебную запись scorch в root.bolt за изменение шарда | закрыто |
| [#91](https://github.com/feenlace/mcp-1c/pull/91) | 11.12.2026 | fix(dump): плоский кэш без одного из шардов не открывается и не переносится в поколение как есть | закрыто |
| [#90](https://github.com/feenlace/mcp-1c/pull/90) | 11.12.2026 | fix(dump): шарды плоского кэша открываются по номеру, а не по строковому порядку имени | закрыто |
| [#88](https://github.com/feenlace/mcp-1c/pull/88) | 10.12.2026 | perf(dump): каталоги выгрузки при подписи и составлении списка модулей читаются параллельно | закрыто |
| [#83](https://github.com/feenlace/mcp-1c/pull/83) | 06.12.2026 | test(cmd): stdout детей запуска проверяется декодером JSON-RPC, отрицательный контроль принимает уведомления list_changed | закрыто |
| [#82](https://github.com/feenlace/mcp-1c/pull/82) | 06.12.2026 | test(cmd): положительный контроль теста serve open считает только проходы сборщика внутри окна | закрыто |
| [#80](https://github.com/feenlace/mcp-1c/pull/80) | 06.12.2026 | fix: count_records и metadata_summary принимают имя метаданных с разложенной «й» | закрыто |
| [#77](https://github.com/feenlace/mcp-1c/pull/77) | 06.12.2026 | test(tools): тест схемы get_object_structure проверяет фразу о названиях вида, а не убранную таблицу | закрыто |
| [#74](https://github.com/feenlace/mcp-1c/pull/74) | 06.12.2026 | fix(dump): metadata_summary возвращает тип объекта любого вида | закрыто |
| [#73](https://github.com/feenlace/mcp-1c/pull/73) | 06.12.2026 | fix(dump): metadata_summary открывает объект любого из 47 видов выгрузки | закрыто |
| [#72](https://github.com/feenlace/mcp-1c/pull/72) | 06.12.2026 | fix(dump): русские названия для видов элементов формы, которых не было в таблице | закрыто |
| [#71](https://github.com/feenlace/mcp-1c/pull/71) | 06.12.2026 | fix(bsl): статья функции, названной целиком, идёт первой | закрыто |
| [#70](https://github.com/feenlace/mcp-1c/pull/70) | 05.12.2026 | test(dump): тест перезагрузки под конкурирующей уборкой ждёт её завершения | закрыто |
| [#69](https://github.com/feenlace/mcp-1c/pull/69) | 05.12.2026 | fix(tools): get_object_structure и get_storage_structure шлют вид и имя так, как их пишет сервис | закрыто |
| [#68](https://github.com/feenlace/mcp-1c/pull/68) | 05.12.2026 | fix(tools): bsl_syntax_help находит имя в том виде, как его пишет вызывающий | закрыто |
| [#67](https://github.com/feenlace/mcp-1c/pull/67) | 05.12.2026 | fix(dump): вид метаданных по русскому множественному числу | закрыто |
| [#63](https://github.com/feenlace/mcp-1c/pull/63) | 02.12.2026 | perf(dump): analyze_subsystems без проверки файла на каждый объект | закрыто |
| [#62](https://github.com/feenlace/mcp-1c/pull/62) | 01.12.2026 | fix(form): язык заголовков, переводы строки и формы журналов, хранилищ настроек и критериев отбора | закрыто |
| [#61](https://github.com/feenlace/mcp-1c/pull/61) | 01.12.2026 | fix(tools): служебные *AttachedFiles английской конфигурации отсекаются как шум | закрыто |
| [#60](https://github.com/feenlace/mcp-1c/pull/60) | 01.12.2026 | fix(tools): английские имена видов и модулей в search_code и analyze_subsystems | закрыто |
| [#59](https://github.com/feenlace/mcp-1c/pull/59) | 01.12.2026 | fix(search_code): regex и exact по выгрузке Конфигуратора без \r от CRLF | закрыто |

## EDT-MCP

### Issue

| № | Дата | Заголовок | Состояние |
|---|---|---|---|
| [#1630](https://github.com/DitriXNew/EDT-MCP/issues/1630) | 25.12.2026 | Navigator tag decorations can stop refreshing: TagDecorationRefresh.schedule calls Display.timerExec off the UI thread | открыто |
| [#1629](https://github.com/DitriXNew/EDT-MCP/issues/1629) | 25.12.2026 | write_module_source append: a new method is glued to the previous one without a blank line | закрыто |
| [#1628](https://github.com/DitriXNew/EDT-MCP/issues/1628) | 25.12.2026 | get_platform_documentation: a global function name without category=builtin returns 30 random type names | закрыто |
| [#1627](https://github.com/DitriXNew/EDT-MCP/issues/1627) | 25.12.2026 | list_modules: metadataType accepts 15 kinds; modules of charts of accounts, sequences, registers and others cannot be filtered | закрыто |
| [#1626](https://github.com/DitriXNew/EDT-MCP/issues/1626) | 25.12.2026 | apply_metadata_changes: an unknown object kind in a later step is found only after earlier steps are written | закрыто |
| [#1625](https://github.com/DitriXNew/EDT-MCP/issues/1625) | 25.12.2026 | get_check_description: severity and type in the description differ from what EDT applies | открыто |
| [#1624](https://github.com/DitriXNew/EDT-MCP/issues/1624) | 25.12.2026 | import_configuration_from_xml: when EDT lacks support for the export's platform version, the answer is "monitor is null" | открыто |
| [#1623](https://github.com/DitriXNew/EDT-MCP/issues/1623) | 25.12.2026 | get_form_layout_snapshot: a refusal comes without isError | закрыто |
| [#1622](https://github.com/DitriXNew/EDT-MCP/issues/1622) | 25.12.2026 | get_outgoing_structures: `method` holds the enclosing method, and the called method is not named | закрыто |
| [#1621](https://github.com/DitriXNew/EDT-MCP/issues/1621) | 25.12.2026 | Metadata cards are incomplete or misleading: module flags of an object with no module file, external data source tables without owner, nine kinds without their main property | открыто |
| [#1620](https://github.com/DitriXNew/EDT-MCP/issues/1620) | 25.12.2026 | get_metadata_details assignable lists properties and values that modify_metadata does not accept | открыто |
| [#1619](https://github.com/DitriXNew/EDT-MCP/issues/1619) | 25.12.2026 | A wrong input is accepted silently: a breakpoint past the end of a module, an unknown projectName, DCS braces in a plain query | открыто |
| [#1618](https://github.com/DitriXNew/EDT-MCP/issues/1618) | 25.12.2026 | apply_quick_fix returns "Applied" when the module did not change; "Fix registered: yes" ignores interactive fixes | открыто |
| [#1617](https://github.com/DitriXNew/EDT-MCP/issues/1617) | 25.12.2026 | rename_metadata_object and find_references: right after a write the code index lags, and the answer reads as complete | закрыто |
| [#1606](https://github.com/DitriXNew/EDT-MCP/issues/1606) | 24.12.2026 | compare_configurations: a finished scoped comparison lists children outside the scope as "not compared yet" and the guide says to poll | закрыто |
| [#1596](https://github.com/DitriXNew/EDT-MCP/issues/1596) | 24.12.2026 | get_metadata_details: print the names the next call takes (property features, web-service handlers) | открыто |
| [#1595](https://github.com/DitriXNew/EDT-MCP/issues/1595) | 24.12.2026 | Metadata model: search members by name, synonym and comment, and filter objects by origin and prefix | закрыто |
| [#1594](https://github.com/DitriXNew/EDT-MCP/issues/1594) | 24.12.2026 | get_method_call_hierarchy: call context (loop, Try) and the core method behind ProceedWithCall | закрыто |
| [#1593](https://github.com/DitriXNew/EDT-MCP/issues/1593) | 24.12.2026 | search_in_code: paging past 500 lines and a filter for files that hold every pattern | закрыто |
| [#1592](https://github.com/DitriXNew/EDT-MCP/issues/1592) | 24.12.2026 | Git tools: unsaved model changes are not checked, and a tag shadows a branch of the same name | закрыто |
| [#1591](https://github.com/DitriXNew/EDT-MCP/issues/1591) | 24.12.2026 | Base configuration plus extension: answers from one project presented as the whole object | открыто |
| [#1590](https://github.com/DitriXNew/EDT-MCP/issues/1590) | 24.12.2026 | Metadata tools: an answer that is cut, partly failed or unresolved reads as complete | открыто |
| [#1589](https://github.com/DitriXNew/EDT-MCP/issues/1589) | 24.12.2026 | Project tools: a scope, language or build state the tool cannot honour still ends in success | открыто |
| [#1588](https://github.com/DitriXNew/EDT-MCP/issues/1588) | 24.12.2026 | update_database / get_tech_log: the answer reads as if the request was met when it was not | закрыто |
| [#1587](https://github.com/DitriXNew/EDT-MCP/issues/1587) | 24.12.2026 | Launch and debug tools: the answer does not match what happened | закрыто |
| [#1586](https://github.com/DitriXNew/EDT-MCP/issues/1586) | 24.12.2026 | BSL tools: a partial scan or unsaved editor text is not said in the answer | открыто |
| [#1573](https://github.com/DitriXNew/EDT-MCP/issues/1573) | 23.12.2026 | get_symbol_info / validate_query: no note when the module has unsaved changes in an open editor | перенесено в сводное [#1586](https://github.com/DitriXNew/EDT-MCP/issues/1586), случай 5 |
| [#1572](https://github.com/DitriXNew/EDT-MCP/issues/1572) | 23.12.2026 | get_outgoing_structures: `truncated` gives no way to the rest, and is true when the record count only reaches the limit | перенесено в сводное [#1586](https://github.com/DitriXNew/EDT-MCP/issues/1586), случай 3 |
| [#1571](https://github.com/DitriXNew/EDT-MCP/issues/1571) | 23.12.2026 | dcs: write actions do not check whether the project's model is still being computed | закрыто |
| [#1570](https://github.com/DitriXNew/EDT-MCP/issues/1570) | 23.12.2026 | go_to_definition / get_markers: a read failure during the scan is reported as an empty result | перенесено в сводное [#1586](https://github.com/DitriXNew/EDT-MCP/issues/1586), случай 2 |
| [#1569](https://github.com/DitriXNew/EDT-MCP/issues/1569) | 23.12.2026 | list_common_pictures: when the picture reader cannot be created, every picture is reported as having no content | перенесено в сводное [#1590](https://github.com/DitriXNew/EDT-MCP/issues/1590), случай 3 |
| [#1568](https://github.com/DitriXNew/EDT-MCP/issues/1568) | 23.12.2026 | rename_metadata_object: the executed report says "Rename Completed" when every refactoring failed | перенесено в сводное [#1590](https://github.com/DitriXNew/EDT-MCP/issues/1590), случай 2 |
| [#1567](https://github.com/DitriXNew/EDT-MCP/issues/1567) | 23.12.2026 | get_job_status: a failed job is returned as a successful tool result (isError is false) | закрыто |
| [#1566](https://github.com/DitriXNew/EDT-MCP/issues/1566) | 23.12.2026 | Guides: examples pass absolute paths that windowed EDT refuses for `&lt;root&gt;/&lt;path&gt;` parameters | открыто |
| [#1565](https://github.com/DitriXNew/EDT-MCP/issues/1565) | 23.12.2026 | get_project_errors: without projectName, a project that is still building can be reported as having no errors | перенесено в сводное [#1589](https://github.com/DitriXNew/EDT-MCP/issues/1589), случай 3 |
| [#1564](https://github.com/DitriXNew/EDT-MCP/issues/1564) | 23.12.2026 | get_method_call_hierarchy: an outgoing walk that fails part-way returns a partial table as complete | перенесено в сводное [#1586](https://github.com/DitriXNew/EDT-MCP/issues/1586), случай 1 |
| [#1558](https://github.com/DitriXNew/EDT-MCP/issues/1558) | 23.12.2026 | set_variable: answers "variable not found" while the frame's locals are still being evaluated | перенесено в сводное [#1587](https://github.com/DitriXNew/EDT-MCP/issues/1587), случай 4 |
| [#1557](https://github.com/DitriXNew/EDT-MCP/issues/1557) | 23.12.2026 | get_variables / set_variable: without threadId, frameIndex is clamped instead of refused, and the answer does not name the frame | перенесено в сводное [#1587](https://github.com/DitriXNew/EDT-MCP/issues/1587), случай 3 |
| [#1556](https://github.com/DitriXNew/EDT-MCP/issues/1556) | 23.12.2026 | get_tech_log: minDurationMs, event, session and property / contains are silently ignored in summary, details and chain | перенесено в сводное [#1588](https://github.com/DitriXNew/EDT-MCP/issues/1588), случай 2 |
| [#1555](https://github.com/DitriXNew/EDT-MCP/issues/1555) | 23.12.2026 | get_tech_log / manage_tech_log export: an explicit UTC offset in from / to is dropped, not converted, so the window moves by hours | закрыто |
| [#1551](https://github.com/DitriXNew/EDT-MCP/issues/1551) | 23.12.2026 | get_metadata_details with many objects: a size cut does not say which objects were left out, and drops the failures block first | перенесено в сводное [#1590](https://github.com/DitriXNew/EDT-MCP/issues/1590), случай 1 |
| [#1550](https://github.com/DitriXNew/EDT-MCP/issues/1550) | 23.12.2026 | get_metadata_details on a non-text, non-DCS template: the refusal does not name the template kind | закрыто |
| [#1549](https://github.com/DitriXNew/EDT-MCP/issues/1549) | 23.12.2026 | read_method_source: startLine is the doc comment's first line; the Procedure / Function line is not given | закрыто |
| [#1548](https://github.com/DitriXNew/EDT-MCP/issues/1548) | 23.12.2026 | get_metadata_details on a web service: operations are listed without their handler procedure | перенесено в сводное [#1596](https://github.com/DitriXNew/EDT-MCP/issues/1596), случай 2 |
| [#1547](https://github.com/DitriXNew/EDT-MCP/issues/1547) | 23.12.2026 | DCS: a union data set's card names its parts without their queries or addresses | открыто |
| [#1546](https://github.com/DitriXNew/EDT-MCP/issues/1546) | 23.12.2026 | get_metadata_objects: no filter by origin (own vs adopted) and no prefix match; Total mixes both origins | перенесено в сводное [#1595](https://github.com/DitriXNew/EDT-MCP/issues/1595), случай 2 |
| [#1545](https://github.com/DitriXNew/EDT-MCP/issues/1545) | 23.12.2026 | search_in_code: no offset in lines / full mode, so more than 500 matching lines cannot be paged | перенесено в сводное [#1593](https://github.com/DitriXNew/EDT-MCP/issues/1593), случай 2 |
| [#1544](https://github.com/DitriXNew/EDT-MCP/issues/1544) | 23.12.2026 | read_module_source: startLine past the end silently returns the last line | закрыто |
| [#1543](https://github.com/DitriXNew/EDT-MCP/issues/1543) | 23.12.2026 | switch_git_branch: a tag with the same short name shadows the local branch | перенесено в сводное [#1592](https://github.com/DitriXNew/EDT-MCP/issues/1592), случай 2 |
| [#1542](https://github.com/DitriXNew/EDT-MCP/issues/1542) | 23.12.2026 | generate_translation_strings / translate_configuration: unknown target languages are not checked, and success echoes the request | перенесено в сводное [#1589](https://github.com/DitriXNew/EDT-MCP/issues/1589), случай 2 |
| [#1541](https://github.com/DitriXNew/EDT-MCP/issues/1541) | 23.12.2026 | compare_configurations: scope entries that match nothing are not reported; a typo can end in "found no differences" | перенесено в сводное [#1589](https://github.com/DitriXNew/EDT-MCP/issues/1589), случай 1 |
| [#1540](https://github.com/DitriXNew/EDT-MCP/issues/1540) | 23.12.2026 | switch_git_branch / git checkout, pull, merge: unsaved EDT model changes are not checked before the work tree is rewritten | перенесено в сводное [#1592](https://github.com/DitriXNew/EDT-MCP/issues/1592), случай 1 |
| [#1539](https://github.com/DitriXNew/EDT-MCP/issues/1539) | 23.12.2026 | import_configuration_from_xml: a folder without Configuration.xml (empty, or one level too high) is imported as external objects and reported as success | открыто |
| [#1538](https://github.com/DitriXNew/EDT-MCP/issues/1538) | 23.12.2026 | run_yaxunit_tests: suite-level errors are dropped, so a run whose suite hook failed reports PASSED | перенесено в сводное [#1587](https://github.com/DitriXNew/EDT-MCP/issues/1587), случай 2 |
| [#1537](https://github.com/DitriXNew/EDT-MCP/issues/1537) | 23.12.2026 | get_configuration_properties on an extension reports base-only settings (dataLockControlMode, modalityUseMode, objectAutonumerationMode) with model defaults | перенесено в сводное [#1591](https://github.com/DitriXNew/EDT-MCP/issues/1591), случай 2 |
| [#1536](https://github.com/DitriXNew/EDT-MCP/issues/1536) | 23.12.2026 | get_method_call_hierarchy: ProceedWithCall does not name the core method it calls, and an interceptor is not shown for the core method | перенесено в сводное [#1594](https://github.com/DitriXNew/EDT-MCP/issues/1594), случай 2 |
| [#1535](https://github.com/DitriXNew/EDT-MCP/issues/1535) | 23.12.2026 | Base plus extension: read tools answer from one project and present it as the whole object | перенесено в сводное [#1591](https://github.com/DitriXNew/EDT-MCP/issues/1591), случай 1 |
| [#1521](https://github.com/DitriXNew/EDT-MCP/issues/1521) | 23.12.2026 | wait_for_break / step: an ended debug session is reported as reason "timeout", and the guide says to call again | перенесено в сводное [#1587](https://github.com/DitriXNew/EDT-MCP/issues/1587), случай 1 |
| [#1520](https://github.com/DitriXNew/EDT-MCP/issues/1520) | 23.12.2026 | update_database: success and action "updated" for any returned state, including UPDATE_REQUIRED and BEING_UPDATED | перенесено в сводное [#1588](https://github.com/DitriXNew/EDT-MCP/issues/1588), случай 1 |
| [#1519](https://github.com/DitriXNew/EDT-MCP/issues/1519) | 23.12.2026 | get_metadata_details: property names are printed split into words, not as the feature names modify_metadata takes | перенесено в сводное [#1596](https://github.com/DitriXNew/EDT-MCP/issues/1596), случай 1 |
| [#1518](https://github.com/DitriXNew/EDT-MCP/issues/1518) | 23.12.2026 | get_method_call_hierarchy: rows do not say whether a call sits in a loop, a Try block or a transaction | перенесено в сводное [#1594](https://github.com/DitriXNew/EDT-MCP/issues/1594), случай 1 |
| [#1517](https://github.com/DitriXNew/EDT-MCP/issues/1517) | 23.12.2026 | No search over the metadata model: attributes by name, synonyms, comments, form captions | перенесено в сводное [#1595](https://github.com/DitriXNew/EDT-MCP/issues/1595), случай 1 |
| [#1514](https://github.com/DitriXNew/EDT-MCP/issues/1514) | 23.12.2026 | Rights on one object: which roles grant right R on X, including roles that grant it through "set rights for new objects" | закрыто |
| [#1511](https://github.com/DitriXNew/EDT-MCP/issues/1511) | 23.12.2026 | Predefined items: hierarchy kind and level limit are checked on move, not on create or an isFolder change | закрыто |
| [#1510](https://github.com/DitriXNew/EDT-MCP/issues/1510) | 23.12.2026 | template_content write: new areas replace a same-named item and skip the name checks; overlapping merges are accepted | закрыто |
| [#1509](https://github.com/DitriXNew/EDT-MCP/issues/1509) | 23.12.2026 | write_module_source: writing a module whose editor has unsaved changes is neither refused nor reported | перенесено в сводное [#1586](https://github.com/DitriXNew/EDT-MCP/issues/1586), случай 4 |
| [#1508](https://github.com/DitriXNew/EDT-MCP/issues/1508) | 23.12.2026 | get_method_call_hierarchy: count a call on Common.CommonModule("X") as a caller when the literal names the module | закрыто |
| [#1505](https://github.com/DitriXNew/EDT-MCP/issues/1505) | 23.12.2026 | list_modules, list_subsystems, role rights in full mode: a capped answer gives no way to the rest | открыто |
| [#1501](https://github.com/DitriXNew/EDT-MCP/issues/1501) | 23.12.2026 | search_in_code: 10-13 s per call on a large configuration even for count or one file - which direction would you accept? | открыто |
| [#1500](https://github.com/DitriXNew/EDT-MCP/issues/1500) | 23.12.2026 | search_in_code: keep only files (or methods) where every given pattern occurs | перенесено в сводное [#1593](https://github.com/DitriXNew/EDT-MCP/issues/1593), случай 1 |
| [#1489](https://github.com/DitriXNew/EDT-MCP/issues/1489) | 23.12.2026 | go_to_definition / search_in_code: point "where is method X defined" to the semantic_search exact-name match | закрыто |
| [#1488](https://github.com/DitriXNew/EDT-MCP/issues/1488) | 23.12.2026 | search_in_code: name the enclosing method of each hit | закрыто |
| [#1487](https://github.com/DitriXNew/EDT-MCP/issues/1487) | 23.12.2026 | get_method_call_hierarchy (callers): name the unresolved same-name call sites and the unverified modules, not just their counts | закрыто |
| [#1486](https://github.com/DitriXNew/EDT-MCP/issues/1486) | 23.12.2026 | find_references: the code step parses every referring module for a line number, so the 45 s budget runs out on heavily used objects, and metadata-only questions cannot skip it | закрыто |
| [#1485](https://github.com/DitriXNew/EDT-MCP/issues/1485) | 23.12.2026 | find_references: event subscriptions whose source is a whole object kind are not reported for a specific object | закрыто |
| [#1403](https://github.com/DitriXNew/EDT-MCP/issues/1403) | 19.12.2026 | Job.schedule()/cancel() clear the caller's interrupt flag: cancel_job keeps a bounded wait running, BoundedJob never reports INTERRUPTED, eight tests depend on timing | закрыто |
| [#1392](https://github.com/DitriXNew/EDT-MCP/issues/1392) | 19.12.2026 | e2e off-UI-thread test (#1225): follow seed jobs, guard parser startup, confirm server-side overlap (post-merge Codex findings on #1366) | закрыто |
| [#1385](https://github.com/DitriXNew/EDT-MCP/issues/1385) | 18.12.2026 | get_objects_by_tags: "Found N objects" undercounts with a limit and counts an object with two tags twice | закрыто |
| [#1384](https://github.com/DitriXNew/EDT-MCP/issues/1384) | 18.12.2026 | Deleting a group leaves its subgroups in groups.yaml, and their objects disappear from the Navigator | закрыто |
| [#1383](https://github.com/DitriXNew/EDT-MCP/issues/1383) | 18.12.2026 | get_symbol_info: a method without parameters is shown as "Procedure X(-)", and Async is dropped from the signature | закрыто |
| [#1382](https://github.com/DitriXNew/EDT-MCP/issues/1382) | 18.12.2026 | "Check for updates" preference takes effect only after a restart; switching to "Never" does not stop the checks | закрыто |
| [#1381](https://github.com/DitriXNew/EDT-MCP/issues/1381) | 18.12.2026 | GET /mcp SSE stream is closed every 600 s by sun.net.httpserver.maxRspTime, heartbeats notwithstanding | закрыто |
| [#1380](https://github.com/DitriXNew/EDT-MCP/issues/1380) | 18.12.2026 | HTTP transport: MCP-Protocol-Version is not allowed by the CORS preflight and is never read | закрыто |
| [#1379](https://github.com/DitriXNew/EDT-MCP/issues/1379) | 18.12.2026 | Progressive disclosure: toolsets enabled by one MCP session are shown to every session and are never reset for a new one | закрыто |
| [#1378](https://github.com/DitriXNew/EDT-MCP/issues/1378) | 18.12.2026 | get_event_log: an unrecognised severity, a time-zone suffix or an impossible date in the filter silently give an empty or shifted result | закрыто |
| [#1377](https://github.com/DitriXNew/EDT-MCP/issues/1377) | 18.12.2026 | Proxy: tools/list keeps outputSchema for a client that declined structuredContent, and initialize echoes any protocolVersion | закрыто |
| [#1376](https://github.com/DitriXNew/EDT-MCP/issues/1376) | 18.12.2026 | run_yaxunit_tests: a run that executed no tests reports "PASSED" when the filter is by tags, by extensions, or empty | закрыто |
| [#1375](https://github.com/DitriXNew/EDT-MCP/issues/1375) | 18.12.2026 | metadata-tags.yaml / groups.yaml: a file the store did not read (unparseable, or pulled outside Eclipse) is overwritten by the next tag or group edit | закрыто |
| [#1373](https://github.com/DitriXNew/EDT-MCP/issues/1373) | 18.12.2026 | find_references: asked from an extension project, an adopted object's base callers are missing and the scope is not stated | закрыто |
| [#1372](https://github.com/DitriXNew/EDT-MCP/issues/1372) | 18.12.2026 | find_references: right after rename_metadata_object the renamed module's BSL caller is missing, with no 'Scan incomplete' note | закрыто |
| [#1371](https://github.com/DitriXNew/EDT-MCP/issues/1371) | 18.12.2026 | delete_metadata: a common module called from BSL is deleted with an empty preview, leaving the call dangling | закрыто |
| [#1370](https://github.com/DitriXNew/EDT-MCP/issues/1370) | 18.12.2026 | search_in_code: a cancelled call leaves its background search job running and holding a search worker | закрыто |
| [#1369](https://github.com/DitriXNew/EDT-MCP/issues/1369) | 18.12.2026 | go_to_definition: a base method intercepted by an extension (&Around / &Before / &After / &ChangeAndValidate) is shown with no hint of the interception | закрыто |
| [#1368](https://github.com/DitriXNew/EDT-MCP/issues/1368) | 18.12.2026 | find_references: a ScheduledJob whose Method name points to a common module is not reported as a reference to that module | закрыто |
| [#1363](https://github.com/DitriXNew/EDT-MCP/issues/1363) | 18.12.2026 | get_method_call_hierarchy: a clean empty answer is a bare "No callers found." - the STATIC-only caveat is only in the tool description | закрыто |
| [#1354](https://github.com/DitriXNew/EDT-MCP/issues/1354) | 17.12.2026 | get_metadata_details: a Russian plural type name (ПланыСчетов.X, ОбщиеМодули.X) answers "Object not found" while Справочники.X works | закрыто |
| [#1266](https://github.com/DitriXNew/EDT-MCP/issues/1266) | 13.12.2026 | get_job_status, search_in_code (+12 tools): waitSeconds has no range in tools/list, so models send out-of-range values | закрыто |
| [#1265](https://github.com/DitriXNew/EDT-MCP/issues/1265) | 13.12.2026 | e2e-ci: mvn-retry.sh does not retry an unresolvable Tycho build extension, and a retry replays Maven's cached failure | закрыто |
| [#1264](https://github.com/DitriXNew/EDT-MCP/issues/1264) | 13.12.2026 | search_in_code, search_in_dcs: read the files on a bounded pool (split out of #1229) | закрыто |
| [#1226](https://github.com/DitriXNew/EDT-MCP/issues/1226) | 11.12.2026 | get_project_errors / get_problem_summary walk every workspace marker on each call: 1.3–3.7 s at 100 000 markers, a one-module filter costs as much as the full list | закрыто |
| [#1225](https://github.com/DitriXNew/EDT-MCP/issues/1225) | 11.12.2026 | Windowed EDT: read tools parse BSL on the UI thread, so concurrent MCP calls queue behind each other and the IDE stalls (3.7 s for a 0.3 s call next to a 10 MB module) | закрыто |
| [#1224](https://github.com/DitriXNew/EDT-MCP/issues/1224) | 11.12.2026 | get_method_call_hierarchy (callers): on a 30 000-module configuration a heavily used method returns 0 callers after the 45 s budget; the single-threaded text walk eats it (search_in_code too) | закрыто |
| [#1197](https://github.com/DitriXNew/EDT-MCP/issues/1197) | 08.12.2026 | write_module_source: no way to write a module over the 500 000-character source limit | закрыто |
| [#1173](https://github.com/DitriXNew/EDT-MCP/issues/1173) | 08.12.2026 | Flaky unit test: ToolWaitBudgetTest.successReturnsTheAnswerAndReleasesAtOnce — workEnded can still be running when call returns | закрыто |
| [#1155](https://github.com/DitriXNew/EDT-MCP/issues/1155) | 07.12.2026 | get_form_layout_snapshot (full mode): form items referenced by layout properties are rolled-back BM objects, reported as unreadable members | закрыто |
| [#1124](https://github.com/DitriXNew/EDT-MCP/issues/1124) | 05.12.2026 | e2e: `write_module_source` adopted-module test fails on a desktop EDT — CI's EDT has no v8codestyle | закрыто |
| [#1112](https://github.com/DitriXNew/EDT-MCP/issues/1112) | 04.12.2026 | e2e translation tests fail on an EDT with 1C:Language Tool installed | закрыто |

### PR

| № | Дата | Заголовок | Состояние |
|---|---|---|---|
| [#1647](https://github.com/DitriXNew/EDT-MCP/pull/1647) | 25.12.2026 | get_form_layout_snapshot: a refusal is a tool error | закрыто |
| [#1646](https://github.com/DitriXNew/EDT-MCP/pull/1646) | 25.12.2026 | write_module_source: append keeps one blank line before a method | закрыто |
| [#1645](https://github.com/DitriXNew/EDT-MCP/pull/1645) | 25.12.2026 | read_method_source: declarationLine finds the keyword after directives on its own line | закрыто |
| [#1643](https://github.com/DitriXNew/EDT-MCP/pull/1643) | 25.12.2026 | import_configuration_from_xml: the answer names the kind of dump it imported | закрыто |
| [#1639](https://github.com/DitriXNew/EDT-MCP/pull/1639) | 25.12.2026 | Tech log: a widened to bound stops before the end of the repeated hour | закрыто |
| [#1635](https://github.com/DitriXNew/EDT-MCP/pull/1635) | 25.12.2026 | Release scan: check a plugin build in a real EDT before it is published | открыто |
| [#1631](https://github.com/DitriXNew/EDT-MCP/pull/1631) | 25.12.2026 | Tech log: a from/to window over a repeated hour keeps the events of both occurrences | закрыто |
| [#1612](https://github.com/DitriXNew/EDT-MCP/pull/1612) | 25.12.2026 | read_method_source: the answer gives the Procedure / Function line as declarationLine | закрыто |
| [#1611](https://github.com/DitriXNew/EDT-MCP/pull/1611) | 25.12.2026 | dcs: a write is refused while EDT computes the model | закрыто |
| [#1609](https://github.com/DitriXNew/EDT-MCP/pull/1609) | 25.12.2026 | wait_for_break test: an ended session is proved unwaited by a seam, not by a clock | закрыто |
| [#1608](https://github.com/DitriXNew/EDT-MCP/pull/1608) | 25.12.2026 | update_database: an unconfirmed update after a terminated client or reassigned ports is marked committed | закрыто |
| [#1605](https://github.com/DitriXNew/EDT-MCP/pull/1605) | 24.12.2026 | Project answers say what they left out: projects still building, scope entries that matched nothing, a translation call that collects nothing | закрыто |
| [#1603](https://github.com/DitriXNew/EDT-MCP/pull/1603) | 24.12.2026 | get_method_call_hierarchy: rows tell loop, Try and Except; an answer names the extension interception | закрыто |
| [#1602](https://github.com/DitriXNew/EDT-MCP/pull/1602) | 24.12.2026 | update_database and get_tech_log answer what was asked: unconfirmed states are errors, event filters outside events are refused | закрыто |
| [#1601](https://github.com/DitriXNew/EDT-MCP/pull/1601) | 24.12.2026 | Debug answers match the session: terminated reason, refused frame index, suite errors, set_variable waits for locals | закрыто |
| [#1583](https://github.com/DitriXNew/EDT-MCP/pull/1583) | 24.12.2026 | Import checks: share external-object root discovery, keep refusal hints inside the Allowed roots | закрыто |
| [#1577](https://github.com/DitriXNew/EDT-MCP/pull/1577) | 24.12.2026 | import_configuration_from_xml: refuse a folder that holds no dump | закрыто |
| [#1576](https://github.com/DitriXNew/EDT-MCP/pull/1576) | 24.12.2026 | Tech log: convert a from/to with a UTC offset to local time | закрыто |
| [#1575](https://github.com/DitriXNew/EDT-MCP/pull/1575) | 24.12.2026 | get_metadata_details: name the template type when refusing an owned template | закрыто |
| [#1574](https://github.com/DitriXNew/EDT-MCP/pull/1574) | 24.12.2026 | read_module_source: refuse a startLine past the end of the module | закрыто |
| [#1560](https://github.com/DitriXNew/EDT-MCP/pull/1560) | 23.12.2026 | Flag get_event_log and set_variable as returning infobase data | закрыто |
| [#1534](https://github.com/DitriXNew/EDT-MCP/pull/1534) | 23.12.2026 | get_metadata_details: an adopted copy says it lists only what the extension holds; Origin column on every adopted object's tables | закрыто |
| [#1533](https://github.com/DitriXNew/EDT-MCP/pull/1533) | 23.12.2026 | search_in_code: metadataType covers every kind that owns modules, in any spelling | закрыто |
| [#1532](https://github.com/DitriXNew/EDT-MCP/pull/1532) | 23.12.2026 | get_project_errors / get_problem_summary / get_markers: refuse a closed project instead of reporting it clean | закрыто |
| [#1531](https://github.com/DitriXNew/EDT-MCP/pull/1531) | 23.12.2026 | Output size guard: cut at a line end and keep surrogate pairs whole | закрыто |
| [#1515](https://github.com/DitriXNew/EDT-MCP/pull/1515) | 23.12.2026 | get_metadata_details on a form: an extension handler shows its call type (Before / After / Instead) | закрыто |
| [#1513](https://github.com/DitriXNew/EDT-MCP/pull/1513) | 23.12.2026 | find_references: subscription rows name handler, event and source; role rows name the rights they set | закрыто |
| [#1512](https://github.com/DitriXNew/EDT-MCP/pull/1512) | 23.12.2026 | get_metadata_details: Indexing and Full Text Search of tabular-section attributes and register dimensions and attributes | закрыто |
| [#1507](https://github.com/DitriXNew/EDT-MCP/pull/1507) | 23.12.2026 | find_references guide: send subsystem and attribute-type questions to scope metadata; name calls through CommonModule("X") | закрыто |
| [#1506](https://github.com/DitriXNew/EDT-MCP/pull/1506) | 23.12.2026 | semantic_search guide: Found counts exact-name matches and ranked hits; exact matches are not capped by top | закрыто |
| [#1494](https://github.com/DitriXNew/EDT-MCP/pull/1494) | 23.12.2026 | Guides: send "where is method X defined" to semantic_search's exact-name match (#1489) | закрыто |
| [#1493](https://github.com/DitriXNew/EDT-MCP/pull/1493) | 23.12.2026 | HTTP transport: refuse an unsupported MCP-Protocol-Version on the legacy path, allow Last-Event-ID (#1380) | закрыто |
| [#1492](https://github.com/DitriXNew/EDT-MCP/pull/1492) | 23.12.2026 | Navigator: show a group whose parent group is missing at the collection root (#1384) | закрыто |
| [#1491](https://github.com/DitriXNew/EDT-MCP/pull/1491) | 23.12.2026 | get_event_log refuses a period bound it cannot compare with the log (#1378) | закрыто |
| [#1490](https://github.com/DitriXNew/EDT-MCP/pull/1490) | 23.12.2026 | get_event_log refuses an unknown severity instead of matching nothing (#1378) | закрыто |
| [#1441](https://github.com/DitriXNew/EDT-MCP/pull/1441) | 21.12.2026 | A method signature shows () for no parameters and starts with Async for an async method (#1383) | закрыто |
| [#1440](https://github.com/DitriXNew/EDT-MCP/pull/1440) | 21.12.2026 | The update check follows its preference without a restart (#1382) | закрыто |
| [#1438](https://github.com/DitriXNew/EDT-MCP/pull/1438) | 21.12.2026 | Deleting a group also deletes its nested groups (#1384) | закрыто |
| [#1437](https://github.com/DitriXNew/EDT-MCP/pull/1437) | 21.12.2026 | get_objects_by_tags: the summary counts each object once and names the tags the limit cut (#1385) | закрыто |
| [#1397](https://github.com/DitriXNew/EDT-MCP/pull/1397) | 19.12.2026 | Tag and group files: an unparseable or externally changed file is not overwritten (#1375) | закрыто |
| [#1394](https://github.com/DitriXNew/EDT-MCP/pull/1394) | 19.12.2026 | run_yaxunit_tests: a finished run that executed no test is never PASSED (#1376) | закрыто |
| [#1388](https://github.com/DitriXNew/EDT-MCP/pull/1388) | 19.12.2026 | Proxy honours each client's negotiation: no outputSchema for a structuredContent opt-out, initialize answers a supported protocol version (#1377) | закрыто |
| [#1366](https://github.com/DitriXNew/EDT-MCP/pull/1366) | 18.12.2026 | Windowed read tools parse BSL on the calling thread, not the UI thread (#1225) | закрыто |
| [#1269](https://github.com/DitriXNew/EDT-MCP/pull/1269) | 13.12.2026 | get_project_errors, get_problem_summary: ask EDT only for the requested project's, severity's and modules' markers (closes #1226) | закрыто |
| [#1229](https://github.com/DitriXNew/EDT-MCP/pull/1229) | 11.12.2026 | get_method_call_hierarchy, search_in_code: bounded parallel reads, stop at the row limit, unload walked modules (closes #1224) | закрыто |
| [#1223](https://github.com/DitriXNew/EDT-MCP/pull/1223) | 11.12.2026 | create_metadata: an HTTP route's template, httpMethod and handler at creation (closes #1207) | закрыто |
| [#1221](https://github.com/DitriXNew/EDT-MCP/pull/1221) | 10.12.2026 | adopt_metadata_object: a stale extension record without an open project is skipped, never read (closes #1208) | закрыто |
| [#1218](https://github.com/DitriXNew/EDT-MCP/pull/1218) | 10.12.2026 | Security docs: what a client can do without a dialog, edt_dialog answers, secrets; the bridge lists only callable tools (closes #1194, closes #1187) | закрыто |
| [#1199](https://github.com/DitriXNew/EDT-MCP/pull/1199) | 09.12.2026 | get_tech_log: a rejected line is reported by file, offset and reason, never by its content (closes #1182) | закрыто |
| [#1175](https://github.com/DitriXNew/EDT-MCP/pull/1175) | 08.12.2026 | Wait budget: a conclusive outcome returns only after its release has run (closes #1173) | закрыто |
| [#1171](https://github.com/DitriXNew/EDT-MCP/pull/1171) | 08.12.2026 | get_form_layout_snapshot: a rolled-back BM object is unreadable, not a member read failure (closes #1155) | закрыто |
| [#1168](https://github.com/DitriXNew/EDT-MCP/pull/1168) | 08.12.2026 | translate_configuration, generate_translation_strings: a LanguageTool pre-write refusal carries no unknown-outcome mark (closes #1147) | закрыто |
| [#1156](https://github.com/DitriXNew/EDT-MCP/pull/1156) | 07.12.2026 | get_form_layout_snapshot: find EDT members declared with a narrower parameter than Object (closes #1135) | закрыто |
| [#1153](https://github.com/DitriXNew/EDT-MCP/pull/1153) | 07.12.2026 | e2e write_module_source: keep the adopted-module interceptor clean under v8codestyle (#1124) | закрыто |
| [#1125](https://github.com/DitriXNew/EDT-MCP/pull/1125) | 06.12.2026 | Log LanguageTool refusals as INFO; translation e2e tests accept an EDT with LanguageTool (#1112) | закрыто |
| [#1069](https://github.com/DitriXNew/EDT-MCP/pull/1069) | 29.11.2026 | Release the request slot when the client cancels a tool call (notifications/cancelled) | закрыто |

## rlm-tools-bsl

### Issue

| № | Дата | Заголовок | Состояние |
|---|---|---|---|
| [#116](https://github.com/Dach-Coin/rlm-tools-bsl/issues/116) | 26.12.2026 | git_search, count_matches: отказ вместо ответа на Linux и на большой выгрузке | открыто |
| [#115](https://github.com/Dach-Coin/rlm-tools-bsl/issues/115) | 25.12.2026 | get_object_full_structure, find_attributes, rlm_execute, rlm_projects: ответ не говорит, что именно не так с вызовом | открыто |
| [#114](https://github.com/Dach-Coin/rlm-tools-bsl/issues/114) | 25.12.2026 | parse_form, find_predefined, find_http_services, find_xdto_packages: проект EDT и выгрузка Конфигуратора дают разные ответы | открыто |
| [#113](https://github.com/Dach-Coin/rlm-tools-bsl/issues/113) | 25.12.2026 | detect_extensions, get_overrides: подключается расширение чужого проекта, правка своего после index update не видна | открыто |
| [#112](https://github.com/Dach-Coin/rlm-tools-bsl/issues/112) | 25.12.2026 | extract_procedures, find_definition, read_procedure: КонецПроцедуры не в начале строки, и следующий метод пропадает | открыто |
| [#111](https://github.com/Dach-Coin/rlm-tools-bsl/issues/111) | 24.12.2026 | Сервер: падение после отмены вызова, гонки при записи projects.json и сборке индекса | открыто |
| [#110](https://github.com/Dach-Coin/rlm-tools-bsl/issues/110) | 24.12.2026 | find_register_writers, find_register_movements: не видно, что регистр пишет и другой код | открыто |
| [#109](https://github.com/Dach-Coin/rlm-tools-bsl/issues/109) | 24.12.2026 | Структура метаданных: часть модулей, реквизитов и элементов не видна, ответ без пометки | открыто |
| [#108](https://github.com/Dach-Coin/rlm-tools-bsl/issues/108) | 24.12.2026 | find_data_path, find_templates, find_attributes: из основной сессии не видны расширения | открыто |
| [#107](https://github.com/Dach-Coin/rlm-tools-bsl/issues/107) | 24.12.2026 | parse_form: существующая форма не попадает в ответ, как будто её нет | открыто |
| [#106](https://github.com/Dach-Coin/rlm-tools-bsl/issues/106) | 24.12.2026 | find_callers_context: вызывающие теряются или приходят чужие, а ответ выглядит полным | открыто |
| [#105](https://github.com/Dach-Coin/rlm-tools-bsl/issues/105) | 24.12.2026 | find_code_usages, find_references_to_object: пропущенные и лишние использования объекта | открыто |
| [#104](https://github.com/Dach-Coin/rlm-tools-bsl/issues/104) | 24.12.2026 | read_procedure, safe_grep, grep, glob_files: устаревший или неверный ответ без пометки | открыто |
| [#103](https://github.com/Dach-Coin/rlm-tools-bsl/issues/103) | 24.12.2026 | extract_queries: запросы теряются, таблицы в tables лишние или не все | открыто |
| [#102](https://github.com/Dach-Coin/rlm-tools-bsl/issues/102) | 23.12.2026 | find_callers_context без индекса: module_hint совпадает с чужим модулем по части имени, и вызывающие теряются | перенесено в сводное [#106](https://github.com/Dach-Coin/rlm-tools-bsl/issues/106), случай 2 |
| [#101](https://github.com/Dach-Coin/rlm-tools-bsl/issues/101) | 23.12.2026 | find_register_writers: подсказать, что запись в регистр из общих модулей не ищется | перенесено в сводное [#110](https://github.com/Dach-Coin/rlm-tools-bsl/issues/110), случай 1 |
| [#100](https://github.com/Dach-Coin/rlm-tools-bsl/issues/100) | 23.12.2026 | parse_form: form_name в другом регистре возвращает [], как будто формы нет | перенесено в сводное [#107](https://github.com/Dach-Coin/rlm-tools-bsl/issues/107), случай 3 |
| [#99](https://github.com/Dach-Coin/rlm-tools-bsl/issues/99) | 23.12.2026 | find_references_to_object и find_code_usages: Метаданные.Справочники.X даёт пустой ответ вместо ссылок или отказа | перенесено в сводное [#105](https://github.com/Dach-Coin/rlm-tools-bsl/issues/105), случай 2 |
| [#98](https://github.com/Dach-Coin/rlm-tools-bsl/issues/98) | 23.12.2026 | find_references_to_object и find_code_usages: ЗадачаСсылка.X, ПланОбменаСсылка.X и похожие имена типов дают пустой ответ | перенесено в сводное [#105](https://github.com/Dach-Coin/rlm-tools-bsl/issues/105), случай 1 |
| [#97](https://github.com/Dach-Coin/rlm-tools-bsl/issues/97) | 23.12.2026 | find_callers_context: русское имя метода в другом регистре даёт ноль или неполный список вызовов | перенесено в сводное [#106](https://github.com/Dach-Coin/rlm-tools-bsl/issues/106), случай 1 |
| [#96](https://github.com/Dach-Coin/rlm-tools-bsl/issues/96) | 23.12.2026 | find_code_usages не видит обращения к менеджеру объекта по имени в квадратных скобках | перенесено в сводное [#105](https://github.com/Dach-Coin/rlm-tools-bsl/issues/105), случай 6 |
| [#95](https://github.com/Dach-Coin/rlm-tools-bsl/issues/95) | 23.12.2026 | find_callers_context: учитывать имя модуля из ОбщийМодуль("Имя") в той же процедуре | перенесено в сводное [#106](https://github.com/Dach-Coin/rlm-tools-bsl/issues/106), случай 7 |
| [#94](https://github.com/Dach-Coin/rlm-tools-bsl/issues/94) | 23.12.2026 | find_register_movements: показывать `_meta.delegates`, когда часть движений пишет модуль менеджера | перенесено в сводное [#110](https://github.com/Dach-Coin/rlm-tools-bsl/issues/110), случай 2 |
| [#93](https://github.com/Dach-Coin/rlm-tools-bsl/issues/93) | 23.12.2026 | find_code_usages(kind='query'): таблица из закомментированной строки запроса считается использованной | закрыто |
| [#92](https://github.com/Dach-Coin/rlm-tools-bsl/issues/92) | 23.12.2026 | find_callers_context: подсказать, что метод перехвачен расширением через &Вместо | перенесено в сводное [#106](https://github.com/Dach-Coin/rlm-tools-bsl/issues/106), случай 6 |
| [#91](https://github.com/Dach-Coin/rlm-tools-bsl/issues/91) | 22.12.2026 | find_code_usages: таблица из закомментированной строки запроса (`\|//`) считается обращением | перенесено в сводное [#105](https://github.com/Dach-Coin/rlm-tools-bsl/issues/105), случай 7 |
| [#90](https://github.com/Dach-Coin/rlm-tools-bsl/issues/90) | 22.12.2026 | get_object_full_structure без индекса теряет макеты: `&lt;Template&gt;Имя&lt;/Template&gt;` не распознаётся | перенесено в сводное [#109](https://github.com/Dach-Coin/rlm-tools-bsl/issues/109), случай 3 |
| [#89](https://github.com/Dach-Coin/rlm-tools-bsl/issues/89) | 22.12.2026 | `find_data_path` и `find_templates` в основной сессии не учитывают расширения и возвращают окончательный отрицательный ответ | перенесено в сводное [#108](https://github.com/Dach-Coin/rlm-tools-bsl/issues/108), случай 1 |
| [#88](https://github.com/Dach-Coin/rlm-tools-bsl/issues/88) | 22.12.2026 | `find_attributes(name=...)` не находит реквизит, который расширение добавило к заимствованному объекту | перенесено в сводное [#108](https://github.com/Dach-Coin/rlm-tools-bsl/issues/108), случай 2 |
| [#87](https://github.com/Dach-Coin/rlm-tools-bsl/issues/87) | 21.12.2026 | find_callers_context: при `module_hint` с несуществующим модулем возвращаются вызовы одноимённого метода из других модулей | перенесено в сводное [#106](https://github.com/Dach-Coin/rlm-tools-bsl/issues/106), случай 4 |
| [#86](https://github.com/Dach-Coin/rlm-tools-bsl/issues/86) | 21.12.2026 | find_code_usages: ссылка на менеджер в строке (`"InformationRegisters.X"`, `"РегистрыСведений.X"`) не попадает в использования | перенесено в сводное [#105](https://github.com/Dach-Coin/rlm-tools-bsl/issues/105), случай 5 |
| [#85](https://github.com/Dach-Coin/rlm-tools-bsl/issues/85) | 21.12.2026 | extract_queries: `Query.Text = "SELECT …" + X` не извлекается, тогда как `Запрос.Текст = "ВЫБРАТЬ …" + X` извлекается | перенесено в сводное [#103](https://github.com/Dach-Coin/rlm-tools-bsl/issues/103), случай 2 |
| [#84](https://github.com/Dach-Coin/rlm-tools-bsl/issues/84) | 21.12.2026 | glob_files на индексе: путь, которого нет, даёт подсказку «matched directories» элементом списка | перенесено в сводное [#104](https://github.com/Dach-Coin/rlm-tools-bsl/issues/104), случай 4 |
| [#83](https://github.com/Dach-Coin/rlm-tools-bsl/issues/83) | 20.12.2026 | analyze_subsystem: объект вне подсистем и несуществующий объект дают одинаковое «не найдены» | перенесено в сводное [#109](https://github.com/Dach-Coin/rlm-tools-bsl/issues/109), случай 4 |
| [#82](https://github.com/Dach-Coin/rlm-tools-bsl/issues/82) | 20.12.2026 | parse_form(object) без form_name теряет пустую форму, если у объекта есть непустые | перенесено в сводное [#107](https://github.com/Dach-Coin/rlm-tools-bsl/issues/107), случай 2 |
| [#81](https://github.com/Dach-Coin/rlm-tools-bsl/issues/81) | 20.12.2026 | find_code_usages: PredefinedValue("Catalog.X.EmptyRef") получает kind=query, фильтр по запросам даёт лишние модули | перенесено в сводное [#105](https://github.com/Dach-Coin/rlm-tools-bsl/issues/105), случай 8 |
| [#80](https://github.com/Dach-Coin/rlm-tools-bsl/issues/80) | 20.12.2026 | Предложение: find_defined_types и find_references_to_object - сохранять вид типа (CatalogRef.X или CatalogObject.X) | перенесено в сводное [#105](https://github.com/Dach-Coin/rlm-tools-bsl/issues/105), случай 9 |
| [#79](https://github.com/Dach-Coin/rlm-tools-bsl/issues/79) | 20.12.2026 | Предложение: find_based_on_documents - показывать в can_be_created_from основания из BasedOn самого документа | перенесено в сводное [#109](https://github.com/Dach-Coin/rlm-tools-bsl/issues/109), случай 5 |
| [#78](https://github.com/Dach-Coin/rlm-tools-bsl/issues/78) | 19.12.2026 | SECURITY.md: приватный канал для сообщения об уязвимости недоступен | открыто |
| [#76](https://github.com/Dach-Coin/rlm-tools-bsl/issues/76) | 19.12.2026 | `_BuildLock` на Linux/macOS: удаление lock-файла при освобождении позволяет двум процессам строить индекс одновременно | перенесено в сводное [#111](https://github.com/Dach-Coin/rlm-tools-bsl/issues/111), случай 3 |
| [#75](https://github.com/Dach-Coin/rlm-tools-bsl/issues/75) | 19.12.2026 | Реестр проектов `projects.json`: при записи из двух процессов одна запись затирает другую | перенесено в сводное [#111](https://github.com/Dach-Coin/rlm-tools-bsl/issues/111), случай 2 |
| [#74](https://github.com/Dach-Coin/rlm-tools-bsl/issues/74) | 19.12.2026 | read_procedure на индексе после правки модуля возвращает чужие строки: `line`/`end_line` берутся из индекса без сверки с файлом | перенесено в сводное [#104](https://github.com/Dach-Coin/rlm-tools-bsl/issues/104), случай 1 |
| [#73](https://github.com/Dach-Coin/rlm-tools-bsl/issues/73) | 19.12.2026 | extract_queries: `ТекстЗапроса = ""` и сравнение `Если ТекстЗапроса = "" Тогда` дают пустые записи запросов | перенесено в сводное [#103](https://github.com/Dach-Coin/rlm-tools-bsl/issues/103), случай 4 |
| [#72](https://github.com/Dach-Coin/rlm-tools-bsl/issues/72) | 19.12.2026 | extract_queries: закомментированные строки внутри текста запроса (`//\|` и `\|//`) обрезают запрос и добавляют в `tables` лишние таблицы | перенесено в сводное [#103](https://github.com/Dach-Coin/rlm-tools-bsl/issues/103), случай 1 |
| [#71](https://github.com/Dach-Coin/rlm-tools-bsl/issues/71) | 18.12.2026 | После отмены rlm_execute клиентом (notifications/cancelled) сервер падает на следующем вызове: AssertionError: Request already responded to (python-sdk 1.x) | перенесено в сводное [#111](https://github.com/Dach-Coin/rlm-tools-bsl/issues/111), случай 1 |
| [#70](https://github.com/Dach-Coin/rlm-tools-bsl/issues/70) | 18.12.2026 | parse_form: форма с повреждённым Form.xml (маркеры конфликта git, обрыв) возвращает [] - как будто формы нет | перенесено в сводное [#107](https://github.com/Dach-Coin/rlm-tools-bsl/issues/107), случай 1 |
| [#69](https://github.com/Dach-Coin/rlm-tools-bsl/issues/69) | 18.12.2026 | find_callers_context: обработчики команд и событий формы, подписок и регламентных заданий - пусто, подсказка ведёт в safe_grep | перенесено в сводное [#106](https://github.com/Dach-Coin/rlm-tools-bsl/issues/106), случай 5 |
| [#68](https://github.com/Dach-Coin/rlm-tools-bsl/issues/68) | 18.12.2026 | safe_grep и grep в открытой сессии повторяют старый ответ после правки файла (кеш результатов без mtime) | перенесено в сводное [#104](https://github.com/Dach-Coin/rlm-tools-bsl/issues/104), случай 2 |
| [#67](https://github.com/Dach-Coin/rlm-tools-bsl/issues/67) | 18.12.2026 | safe_grep: литерал со спецсимволами молча читается как regex (лишние строки или пустой ответ) | перенесено в сводное [#104](https://github.com/Dach-Coin/rlm-tools-bsl/issues/104), случай 3 |
| [#66](https://github.com/Dach-Coin/rlm-tools-bsl/issues/66) | 18.12.2026 | find_definition: на имя, которого нет, пустой ответ без подсказки (find_callers_context и find_path подсказывают) | перенесено в сводное [#104](https://github.com/Dach-Coin/rlm-tools-bsl/issues/104), случай 5 |
| [#65](https://github.com/Dach-Coin/rlm-tools-bsl/issues/65) | 17.12.2026 | find_references_to_object: ссылки из параметра сеанса, параметра функциональных опций и последовательности не находятся, ответ помечен полным | перенесено в сводное [#105](https://github.com/Dach-Coin/rlm-tools-bsl/issues/105), случай 3 |
| [#64](https://github.com/Dach-Coin/rlm-tools-bsl/issues/64) | 17.12.2026 | extract_queries: при источниках через запятую (ИЗ А, Б) в tables попадает только первая таблица | перенесено в сводное [#103](https://github.com/Dach-Coin/rlm-tools-bsl/issues/103), случай 3 |
| [#63](https://github.com/Dach-Coin/rlm-tools-bsl/issues/63) | 17.12.2026 | Не видны модули бота, сервиса интеграции, WebSocket-клиента и последовательности, признаки учёта плана счетов, графы журнала и ссылки по типу DataProcessorObject/ReportObject | перенесено в сводное [#105](https://github.com/Dach-Coin/rlm-tools-bsl/issues/105), случай 4, [#109](https://github.com/Dach-Coin/rlm-tools-bsl/issues/109), случай 1 |
| [#62](https://github.com/Dach-Coin/rlm-tools-bsl/issues/62) | 17.12.2026 | Английский вариант встроенного языка: перехваты расширения, функциональные опции, ввод на основании, писатели регистра, фоновые запуски и печатные формы не видны, ответ без пометки | открыто |
| [#61](https://github.com/Dach-Coin/rlm-tools-bsl/issues/61) | 17.12.2026 | find_predefined: вложенные в группу предопределённые элементы не видны; поиск по имени не находит элемент плана видов расчёта | перенесено в сводное [#109](https://github.com/Dach-Coin/rlm-tools-bsl/issues/109), случай 2 |
| [#60](https://github.com/Dach-Coin/rlm-tools-bsl/issues/60) | 17.12.2026 | find_callers_context: вызов цепочкой ОбщийМодуль("X").Метод() и запуск по имени из строки не находятся, ответ помечен полным | перенесено в сводное [#106](https://github.com/Dach-Coin/rlm-tools-bsl/issues/106), случай 3 |
| [#52](https://github.com/Dach-Coin/rlm-tools-bsl/issues/52) | 15.12.2026 | Журналы сеансов Claude Code с rlm-tools-bsl 1.53.0: при правилах из README агент не вызывает сервер | открыто |

### PR

| № | Дата | Заголовок | Состояние |
|---|---|---|---|
| [#77](https://github.com/Dach-Coin/rlm-tools-bsl/pull/77) | 19.12.2026 | fix: перехваты расширения на английском варианте встроенного языка | открыто |

## unica

### Issue

| № | Дата | Заголовок | Состояние |
|---|---|---|---|
| [#3812](https://github.com/IngvarConsulting/unica/issues/3812) | 25.12.2026 | search corpus: references пишет «metadata UUID is also declared by this object» о самом объекте: бот, критерий отбора, последовательность, сервис интеграции | открыто |
| [#3807](https://github.com/IngvarConsulting/unica/issues/3807) | 25.12.2026 | unica.apply, unica.view, unica --version: операция или отказ не подсказывают верный следующий шаг | открыто |
| [#3806](https://github.com/IngvarConsulting/unica/issues/3806) | 25.12.2026 | unica.apply, unica.check: битые ссылки и занятые имена проходят без замечаний | открыто |
| [#3805](https://github.com/IngvarConsulting/unica/issues/3805) | 25.12.2026 | unica.view: признаки учёта, последовательности, макеты и типы исправной выгрузки не читаются или выглядят пустыми | открыто |
| [#3804](https://github.com/IngvarConsulting/unica/issues/3804) | 25.12.2026 | unica.apply: новый регистр дописывается в чужой документ, а заданный indexing затирается, в ответе об этом ничего нет | открыто |
| [#3803](https://github.com/IngvarConsulting/unica/issues/3803) | 24.12.2026 | Методы внешних обработок и отчётов: Caller/Callee отвечает unavailable, а поиск по символам не даёт адреса | открыто |
| [#3802](https://github.com/IngvarConsulting/unica/issues/3802) | 24.12.2026 | search corpus: references смотрит только набор самого объекта, но всегда отвечает sourceCoverage.complete: true | открыто |
| [#3800](https://github.com/IngvarConsulting/unica/issues/3800) | 24.12.2026 | Предложение: search без совпадений из-за регистра букв - подсказать в next вызов с ignoreCase | открыто |
| [#3799](https://github.com/IngvarConsulting/unica/issues/3799) | 24.12.2026 | unica.check: один модуль не в UTF-8 ломает проверку исправных модулей набора, файл и причина не названы | открыто |
| [#3798](https://github.com/IngvarConsulting/unica/issues/3798) | 24.12.2026 | view Caller/Callee: вызов из расширения не виден с обеих сторон, ответ при этом ready и без limits | открыто |
| [#3795](https://github.com/IngvarConsulting/unica/issues/3795) | 23.12.2026 | search с regex: true не использует git grep и на выгрузке в Git примерно в 4 раза медленнее буквального | открыто |
| [#3794](https://github.com/IngvarConsulting/unica/issues/3794) | 23.12.2026 | view Caller/Callee: на большой конфигурации отказ provider_limit_exceeded, если среди соседей есть метод модуля формы или команды | открыто |
| [#3792](https://github.com/IngvarConsulting/unica/issues/3792) | 23.12.2026 | temp_tree.remove_tree на Linux падает с TypeError, если в папку ещё пишут | открыто |
| [#3790](https://github.com/IngvarConsulting/unica/issues/3790) | 22.12.2026 | Тест replacing_external_root… падает на macOS, Unica Nightly красная с 21.12 | открыто |
| [#3776](https://github.com/IngvarConsulting/unica/issues/3776) | 22.12.2026 | Просроченные квитанции вызовов не удаляются: после нескольких тысяч вызовов демон не успевает запуститься за 30 секунд | открыто |
| [#3775](https://github.com/IngvarConsulting/unica/issues/3775) | 21.12.2026 | search, role: symbol: при наличии расширения методы основной конфигурации не находятся, ответ при этом searchComplete: true | открыто |
| [#3774](https://github.com/IngvarConsulting/unica/issues/3774) | 21.12.2026 | unica.docs: в попаданиях справки приходят PNG-файлы, их байты попадают в `title` и `snippet` | открыто |
| [#3773](https://github.com/IngvarConsulting/unica/issues/3773) | 21.12.2026 | search names: без совпадений ответ `nearest:name` листает весь каталог имён, порога близости нет | открыто |
| [#3767](https://github.com/IngvarConsulting/unica/issues/3767) | 21.12.2026 | search names: объект находится только по первому синониму в файле, по остальным языкам - нет, ответ помечен как полный | открыто |
| [#3766](https://github.com/IngvarConsulting/unica/issues/3766) | 21.12.2026 | unica.docs: на имя метода, которого нет в справке, ответ выглядит найденным — нет признака точного совпадения | открыто |
| [#3756](https://github.com/IngvarConsulting/unica/issues/3756) | 20.12.2026 | Граф вызовов: модуль набора записей регистра не поддерживается - вызывающий из RecordSetModule не попадает в Caller (unaddressablePeer) | открыто |
| [#3751](https://github.com/IngvarConsulting/unica/issues/3751) | 18.12.2026 | Перехват метода расширением (&Around/&Before/&After/&ChangeAndValidate) не виден со стороны базового метода | открыто |
| [#3750](https://github.com/IngvarConsulting/unica/issues/3750) | 18.12.2026 | view Caller: вызов из модуля общей команды не адресуется (total 0, unaddressablePeer), у методов модуля общей команды нет Caller/Callee | открыто |
| [#3749](https://github.com/IngvarConsulting/unica/issues/3749) | 18.12.2026 | search, role: symbol: определение и ссылка в ответе не различаются, на опечатку - пусто без похожих имён | открыто |
| [#3738](https://github.com/IngvarConsulting/unica/issues/3738) | 17.12.2026 | search (names): предопределённые элементы не находятся по имени, а пустой ответ помечен полным | открыто |
| [#3737](https://github.com/IngvarConsulting/unica/issues/3737) | 17.12.2026 | План видов характеристик с предопределённой группой (&lt;Type/&gt;) не читается: «observed type variants must not be empty», outcome fixSource | открыто |
| [#3736](https://github.com/IngvarConsulting/unica/issues/3736) | 17.12.2026 | code-search обещает подписки у узла объекта, но их там нет; corpus: references пропускает подписки на все объекты вида | открыто |
| [#3735](https://github.com/IngvarConsulting/unica/issues/3735) | 17.12.2026 | Граф вызовов: Common.CommonModule("X"), вызов цепочкой и запуск по имени из строки не попадают в Caller, пометки об этом нет | открыто |
| [#3734](https://github.com/IngvarConsulting/unica/issues/3734) | 17.12.2026 | Windows, обычный запуск плагина: после закрытия первого сеанса поиск по символам отказывает во всех следующих (`search provider failed`) | открыто |
| [#3670](https://github.com/IngvarConsulting/unica/issues/3670) | 12.12.2026 | Регрессия #3220 после #3353: в Claude Code долгий unica.search возвращает квитанцию на unica.task.result, которого нет в каталоге | открыто |
| [#3599](https://github.com/IngvarConsulting/unica/issues/3599) | 09.12.2026 | view: каждое чтение узла заново читает и разбирает Ext/ParentConfigurations.bin мимо кеша актора | закрыто |
| [#3576](https://github.com/IngvarConsulting/unica/issues/3576) | 09.12.2026 | Поля диаграммы, планировщика и диаграммы Ганта: event.bind отказывает с FORM_EVENT_TARGET_NOT_FOUND, а их привязка в XML блокирует правки формы | открыто |
| [#3575](https://github.com/IngvarConsulting/unica/issues/3575) | 09.12.2026 | Interface и area: нормативные области модуля распознаются только по русским именам | открыто |
| [#3574](https://github.com/IngvarConsulting/unica/issues/3574) | 09.12.2026 | event.implement: при английском варианте встроенного языка метод обработчика генерируется по-русски | открыто |
| [#3573](https://github.com/IngvarConsulting/unica/issues/3573) | 09.12.2026 | Таблицы имён расходятся со справкой платформы: символы #Если, CallbackDescription, WebСервис, события по короткому адресу, типы формы и СКД, сигнатура чужого события | открыто |
| [#3571](https://github.com/IngvarConsulting/unica/issues/3571) | 09.12.2026 | Объявить destructiveHint, idempotentHint и openWorldHint у инструментов MCP по их поведению | открыто |
| [#3416](https://github.com/IngvarConsulting/unica/issues/3416) | 29.11.2026 | unica.search: буквальный поиск на крупной конфигурации идёт минутами | открыто |

### PR

| № | Дата | Заголовок | Состояние |
|---|---|---|---|
| [#3793](https://github.com/IngvarConsulting/unica/pull/3793) | 23.12.2026 | Повторять на Linux удаление занятой временной папки | открыто |
| [#3791](https://github.com/IngvarConsulting/unica/pull/3791) | 22.12.2026 | Исправить на macOS тест смены внешнего корня | открыто |
| [#3789](https://github.com/IngvarConsulting/unica/pull/3789) | 22.12.2026 | Предлагать при опечатке только близкие имена | открыто |
| [#3788](https://github.com/IngvarConsulting/unica/pull/3788) | 22.12.2026 | Распознавать символы препроцессора из справки платформы | открыто |
| [#3787](https://github.com/IngvarConsulting/unica/pull/3787) | 22.12.2026 | Показывать в графе вызовов модули набора записей, константы и сеанса | открыто |
| [#3786](https://github.com/IngvarConsulting/unica/pull/3786) | 22.12.2026 | Находить в Binding обработчики из New CallbackDescription | открыто |
| [#3415](https://github.com/IngvarConsulting/unica/pull/3415) | 29.11.2026 | Объявлять readOnlyHint у инструментов чтения | закрыто |

## bsl-analyzer

### Issue

| № | Дата | Заголовок | Состояние |
|---|---|---|---|
| [#1250](https://github.com/itrous/bsl-analyzer/issues/1250) | 26.12.2026 | MCP по HTTP: заголовок Origin не проверяется | открыто |
| [#1249](https://github.com/itrous/bsl-analyzer/issues/1249) | 26.12.2026 | SelfAssign: ложное сообщение на строке, которая объявляет тип переменной (`Контекст = Контекст; // см. НовыйКонтекст`) | открыто |
| [#1231](https://github.com/itrous/bsl-analyzer/issues/1231) | 25.12.2026 | metadata, symbol_info: лишние реквизиты плана обмена, потерян обработчик команды формы, столбцы сдвинуты в файле с BOM | открыто |
| [#1226](https://github.com/itrous/bsl-analyzer/issues/1226) | 25.12.2026 | Предложение: перед публикацией сверять ответы собранной программы с прошлым выпуском | открыто |
| [#1221](https://github.com/itrous/bsl-analyzer/issues/1221) | 25.12.2026 | MCP symbol_info, diagnostics, references, metadata, graph: файл удалили во время запроса, в ответ internal handler panic | закрыто |
| [#1219](https://github.com/itrous/bsl-analyzer/issues/1219) | 25.12.2026 | diagnostics snippet, symbol_info, syntax_help, query validate: лишнее замечание, смешанный язык, неудобные имена и номера строк | закрыто |
| [#1218](https://github.com/itrous/bsl-analyzer/issues/1218) | 25.12.2026 | metadata: в счёте не все объекты, у константы нет типа, root_id не подходит соседним инструментам | закрыто |
| [#1217](https://github.com/itrous/bsl-analyzer/issues/1217) | 25.12.2026 | search search_code: по ответу не видно, что индекс сломан, кэш занят, файл не прочитан или находка не поместилась | открыто |
| [#1216](https://github.com/itrous/bsl-analyzer/issues/1216) | 25.12.2026 | graph, references, symbol_info: уверенный, но неверный ответ - пропущен вызов, приписан чужой, не замечена опечатка | открыто |
| [#1215](https://github.com/itrous/bsl-analyzer/issues/1215) | 25.12.2026 | Включить закрытые сообщения об уязвимостях (Private vulnerability reporting) | закрыто |
| [#1208](https://github.com/itrous/bsl-analyzer/issues/1208) | 24.12.2026 | graph: у внешней обработки без конфигурации таблицы регистров из запросов не дают query_ref, а ответ помечен полным | закрыто |
| [#1197](https://github.com/itrous/bsl-analyzer/issues/1197) | 24.12.2026 | UnresolvedField и UnresolvedMethodCall на верном коде: ветка с неизвестным типом не попадает в тип результата функции | закрыто |
| [#1183](https://github.com/itrous/bsl-analyzer/issues/1183) | 23.12.2026 | Ложный UnknownFieldInQuery: «Наименование» задачи | закрыто |
| [#1182](https://github.com/itrous/bsl-analyzer/issues/1182) | 23.12.2026 | Ложный TypeMismatch: ПоказатьПредупреждение(Неопределено, "Текст") | закрыто |
| [#1181](https://github.com/itrous/bsl-analyzer/issues/1181) | 23.12.2026 | Ложный TypeMismatch: Новый ОписаниеТипов("Строка", , , , Новый КвалификаторыСтроки(50)) | закрыто |
| [#1180](https://github.com/itrous/bsl-analyzer/issues/1180) | 23.12.2026 | UnusedLocalMethod: обработчики событий хранилища настроек названы неиспользуемыми | закрыто |
| [#1179](https://github.com/itrous/bsl-analyzer/issues/1179) | 23.12.2026 | search_code: по «Модуль.Метод» находятся вызовы, но не определение | открыто |
| [#1178](https://github.com/itrous/bsl-analyzer/issues/1178) | 23.12.2026 | metadata object: карточка больше бюджета пропадает целиком, хватает 30 реквизитов | закрыто |
| [#1177](https://github.com/itrous/bsl-analyzer/issues/1177) | 23.12.2026 | graph и references: вызов ОбщегоНазначения.ОбщийМодуль("Имя").Метод() одной строкой не находится | закрыто |
| [#1176](https://github.com/itrous/bsl-analyzer/issues/1176) | 23.12.2026 | graph callers: вызов метода объекта через переменную теряется, а ответ помечен complete | закрыто |
| [#1175](https://github.com/itrous/bsl-analyzer/issues/1175) | 23.12.2026 | graph callers: метод регламентного задания получает «0 вызывающих» и complete | открыто |
| [#1174](https://github.com/itrous/bsl-analyzer/issues/1174) | 23.12.2026 | MCP завершается целиком на цепочке из 200-225 функций, где каждая возвращает результат следующей | закрыто |
| [#1173](https://github.com/itrous/bsl-analyzer/issues/1173) | 23.12.2026 | Файл настроек JSON с BOM не читается, программа не запускается | закрыто |
| [#1164](https://github.com/itrous/bsl-analyzer/issues/1164) | 23.12.2026 | metadataRename: имена внутри вложенной таблицы запроса `З.Состав.(…)` остаются прежними, а план помечен canApply: true | открыто |
| [#1160](https://github.com/itrous/bsl-analyzer/issues/1160) | 23.12.2026 | MCP graph: на большой конфигурации догнать правку за 60 с не удаётся, и граф больше не обновляется | открыто |
| [#1159](https://github.com/itrous/bsl-analyzer/issues/1159) | 23.12.2026 | MCP: файл изменён и возвращён во время построения базы, и ответы по нему навсегда остаются loading | закрыто |
| [#1157](https://github.com/itrous/bsl-analyzer/issues/1157) | 23.12.2026 | metadataRename: при отказе в `problems` нет пути к файлу, который мешает переименованию | открыто |
| [#1155](https://github.com/itrous/bsl-analyzer/issues/1155) | 23.12.2026 | metadataRename: значение перечисления в ЗНАЧЕНИЕ(…) и реквизит после ВЫРАЗИТЬ(…) остаются со старым именем, а план помечен canApply: true | закрыто |
| [#1154](https://github.com/itrous/bsl-analyzer/issues/1154) | 23.12.2026 | metadataRename: файл Languages/&lt;Язык&gt;.xml не попадает в индекс, на выгрузке Конфигуратора переименование всегда отказывает | закрыто |
| [#1149](https://github.com/itrous/bsl-analyzer/issues/1149) | 23.12.2026 | references: объект из ВЫРАЗИТЬ, ЗНАЧЕНИЕ и ССЫЛКА в тексте запроса не находится | закрыто |
| [#1148](https://github.com/itrous/bsl-analyzer/issues/1148) | 23.12.2026 | graph: таблица из соединения в отдельном литерале теряется, ответ помечен полным | закрыто |
| [#1147](https://github.com/itrous/bsl-analyzer/issues/1147) | 23.12.2026 | graph: `ССЫЛКА Справочник.X` в запросе не даёт связи query_ref, ответ помечен полным | закрыто |
| [#1146](https://github.com/itrous/bsl-analyzer/issues/1146) | 23.12.2026 | MCP: сеанс закрывается, если Configuration.xml на мгновение пропал, например при git switch | открыто |
| [#1145](https://github.com/itrous/bsl-analyzer/issues/1145) | 23.12.2026 | MCP graph: ещё три расхождения после правки файла: одноимённый модуль в расширении, метод менеджера, удалённый Module.bsl | открыто |
| [#1144](https://github.com/itrous/bsl-analyzer/issues/1144) | 23.12.2026 | MCP graph: сохранили ещё один модуль, пока граф обновляется, и он больше не обновляется до перезапуска | закрыто |
| [#1143](https://github.com/itrous/bsl-analyzer/issues/1143) | 23.12.2026 | metadata: карточка роли повторяет написание имени из запроса | закрыто |
| [#1141](https://github.com/itrous/bsl-analyzer/issues/1141) | 23.12.2026 | MCP search_code: по изменённому файлу находятся части слов, по неизменённому только целые | открыто |
| [#1140](https://github.com/itrous/bsl-analyzer/issues/1140) | 23.12.2026 | MCP graph: после правки файла ответ расходится с построением с нуля, шесть случаев | открыто |
| [#1138](https://github.com/itrous/bsl-analyzer/issues/1138) | 23.12.2026 | MCP metadata object: подсистема, функциональная опция, общая команда и картинка не находятся, если регистр русских букв другой | закрыто |
| [#1135](https://github.com/itrous/bsl-analyzer/issues/1135) | 23.12.2026 | Справка установленной платформы 8.3.24 отвергается целиком: нет типа BinaryDataStorageDataContent | закрыто |
| [#1134](https://github.com/itrous/bsl-analyzer/issues/1134) | 23.12.2026 | Не известны функции Получить/УстановитьОтключениеЗащитыОтОпасныхДействий (8.3.27) | открыто |
| [#1133](https://github.com/itrous/bsl-analyzer/issues/1133) | 23.12.2026 | ReadOnlyPropertyAssignment на правильную запись в Значение ячейки табличного документа | закрыто |
| [#1132](https://github.com/itrous/bsl-analyzer/issues/1132) | 23.12.2026 | Ложный TypeMismatch: удаление колонки дерева значений по имени и копирование ЧтениеДанных в поток | закрыто |
| [#1130](https://github.com/itrous/bsl-analyzer/issues/1130) | 23.12.2026 | Каталог платформы: 47 неверных имён, верное английское имя не узнаётся | открыто |
| [#1128](https://github.com/itrous/bsl-analyzer/issues/1128) | 23.12.2026 | references: отбор area_root_id и area_path_prefix молча убирает все находки в XML | закрыто |
| [#1127](https://github.com/itrous/bsl-analyzer/issues/1127) | 23.12.2026 | MCP metadata object: «не найден» на большой конфигурации отвечает 14-21 секунду | закрыто |
| [#1125](https://github.com/itrous/bsl-analyzer/issues/1125) | 22.12.2026 | MCP graph: перехватчик &Вместо с ПродолжитьВызов не связан с исходным методом | открыто |
| [#1118](https://github.com/itrous/bsl-analyzer/issues/1118) | 22.12.2026 | MCP syntax_help: метод прикладного объекта не находится по английскому имени без типа (`FindByCode`, `CreateItem`) | закрыто |
| [#1116](https://github.com/itrous/bsl-analyzer/issues/1116) | 22.12.2026 | graph: имена из текста, дописанного к запросу отдельным присваиванием, не дают связи query_ref | открыто |
| [#1115](https://github.com/itrous/bsl-analyzer/issues/1115) | 22.12.2026 | graph: `VALUE(Catalog.X.EmptyRef)` внутри вложенной таблицы запроса не даёт связи query_ref | открыто |
| [#1110](https://github.com/itrous/bsl-analyzer/issues/1110) | 22.12.2026 | references: не находятся состав определяемого типа и `Тип("СправочникСсылка.X")` | открыто |
| [#1109](https://github.com/itrous/bsl-analyzer/issues/1109) | 22.12.2026 | metadata object: в карточке документа нет свойства «Проведение» (Posting) | закрыто |
| [#1108](https://github.com/itrous/bsl-analyzer/issues/1108) | 22.12.2026 | graph: таблица из соединения в фигурных скобках `{ЛЕВОЕ СОЕДИНЕНИЕ …}` не даёт query_ref, а ответ помечен полным | закрыто |
| [#1106](https://github.com/itrous/bsl-analyzer/issues/1106) | 22.12.2026 | MCP metadata: на большой конфигурации каждый запрос отсутствующего объекта ждёт 18-31 с | закрыто |
| [#1103](https://github.com/itrous/bsl-analyzer/issues/1103) | 22.12.2026 | QueryParseError на рабочем запросе: после сравнения не разбирается В (ВЫБРАТЬ …) | закрыто |
| [#1102](https://github.com/itrous/bsl-analyzer/issues/1102) | 22.12.2026 | CI на Windows не запускает 20 тестов, написанных только для Windows | закрыто |
| [#1101](https://github.com/itrous/bsl-analyzer/issues/1101) | 22.12.2026 | flaky: пять тестов красят CI без связи с правкой, причины и готовые исправления | открыто |
| [#1096](https://github.com/itrous/bsl-analyzer/issues/1096) | 22.12.2026 | CI: после упавшего теста на develop кэш сборки не сохраняется, следующие прогоны собирают всё заново | закрыто |
| [#1095](https://github.com/itrous/bsl-analyzer/issues/1095) | 22.12.2026 | CI: разделить интеграционные тесты на три части, прогон PR станет короче на 3-5 минут | закрыто |
| [#1094](https://github.com/itrous/bsl-analyzer/issues/1094) | 22.12.2026 | UnknownFieldInQuery: поле «УточнениеПериода» регистра бухгалтерии считается несуществующим | открыто |
| [#1087](https://github.com/itrous/bsl-analyzer/issues/1087) | 22.12.2026 | graph: ссылка `Справочники.X` и значение `Перечисления.X.Значение` не дают связи с объектом | закрыто |
| [#1086](https://github.com/itrous/bsl-analyzer/issues/1086) | 22.12.2026 | graph: запрос пакета, стоящий после вставленного вызова функции, не разбирается | открыто |
| [#1085](https://github.com/itrous/bsl-analyzer/issues/1085) | 22.12.2026 | graph: вызов через переменную теряется, если ей сначала присвоено `Неопределено` | открыто |
| [#1084](https://github.com/itrous/bsl-analyzer/issues/1084) | 22.12.2026 | graph: вызов через `Common.CommonModule("Имя")` не раскрывается в коде на английском | закрыто |
| [#1083](https://github.com/itrous/bsl-analyzer/issues/1083) | 22.12.2026 | graph: поле табличной части из запроса становится реквизитом самого объекта | открыто |
| [#1082](https://github.com/itrous/bsl-analyzer/issues/1082) | 22.12.2026 | search_code: нет `graph_id` у методов форм, если каталог выгрузки подключён ссылкой | открыто |
| [#1081](https://github.com/itrous/bsl-analyzer/issues/1081) | 22.12.2026 | search_code: у метода длиннее 32 КБ в `symbol` и `graph_id` попадает «(часть N)» | закрыто |
| [#1075](https://github.com/itrous/bsl-analyzer/issues/1075) | 22.12.2026 | MCP metadata, graph, symbol_info: четыре неполных ответа о метаданных | закрыто |
| [#1074](https://github.com/itrous/bsl-analyzer/issues/1074) | 22.12.2026 | MCP graph: модуль сеанса считается клиентским | открыто |
| [#1073](https://github.com/itrous/bsl-analyzer/issues/1073) | 22.12.2026 | MCP graph resolve: реквизит, названный как стандартный, не находится | открыто |
| [#1072](https://github.com/itrous/bsl-analyzer/issues/1072) | 22.12.2026 | MCP graph: одноимённые методы основной конфигурации и расширения сливаются в один узел | открыто |
| [#1071](https://github.com/itrous/bsl-analyzer/issues/1071) | 22.12.2026 | MCP metadata: формы и макеты регистров недоступны, а для несуществующего объекта приходит пустой список | закрыто |
| [#1070](https://github.com/itrous/bsl-analyzer/issues/1070) | 22.12.2026 | MCP metadata: tree с фильтром не показывает объекты расширений | закрыто |
| [#1069](https://github.com/itrous/bsl-analyzer/issues/1069) | 22.12.2026 | MCP metadata: у набора-объединения СКД не видны вложенные наборы и их запросы | закрыто |
| [#1068](https://github.com/itrous/bsl-analyzer/issues/1068) | 22.12.2026 | ExcessiveAutoTestCheck зависит от пробелов и регистра | открыто |
| [#1067](https://github.com/itrous/bsl-analyzer/issues/1067) | 22.12.2026 | Запрос: обращение к несуществующему псевдониму источника не сообщается | открыто |
| [#1066](https://github.com/itrous/bsl-analyzer/issues/1066) | 22.12.2026 | CLI: паника при закрытом выводе и чужое описание команд в справке | открыто |
| [#1065](https://github.com/itrous/bsl-analyzer/issues/1065) | 22.12.2026 | Опечатка в имени параметра правила и неверное значение отбрасываются молча | открыто |
| [#1064](https://github.com/itrous/bsl-analyzer/issues/1064) | 22.12.2026 | WrongUseOfRollbackTransactionMethod не срабатывает на примере из собственной документации | закрыто |
| [#1063](https://github.com/itrous/bsl-analyzer/issues/1063) | 22.12.2026 | Модуль: неверные операторы и пропущенные обязательные части не дают ParseError | открыто |
| [#1062](https://github.com/itrous/bsl-analyzer/issues/1062) | 22.12.2026 | Запрос: незавершённые конструкции и незакрытая строка проходят без QueryParseError | открыто |
| [#1061](https://github.com/itrous/bsl-analyzer/issues/1061) | 22.12.2026 | MCP syntax_help: на имя метода, который есть у многих типов, приходит пустой текст | закрыто |
| [#1060](https://github.com/itrous/bsl-analyzer/issues/1060) | 22.12.2026 | MCP metadata: object_type=ОбщийМодуль указан в описании, но ни один модуль не находится | закрыто |
| [#1059](https://github.com/itrous/bsl-analyzer/issues/1059) | 22.12.2026 | После #1054 у объекта из ПолучитьОбъект() нет типа: пропали автодополнение, подсказка и поиск опечаток | закрыто |
| [#1058](https://github.com/itrous/bsl-analyzer/issues/1058) | 22.12.2026 | Факты платформы после #1054: пять описаний, из-за которых правильный код получает находки | открыто |
| [#1057](https://github.com/itrous/bsl-analyzer/issues/1057) | 22.12.2026 | TypeMismatch вместо PossiblyUndefinedValue: вердикт зависит от порядка вариантов вызова | закрыто |
| [#1056](https://github.com/itrous/bsl-analyzer/issues/1056) | 22.12.2026 | TypeMismatch: после #1054 параметр с базовым типом EDT не принимает конкретный тип (ЧтениеXML, ПотокВПамяти, ДокументDOM) | открыто |
| [#1055](https://github.com/itrous/bsl-analyzer/issues/1055) | 22.12.2026 | PlatformMemberNewerThanMinVersion: после #1054 переименованные элементы платформы получили версию переименования | открыто |

### PR

| № | Дата | Заголовок | Состояние |
|---|---|---|---|
| [#1251](https://github.com/itrous/bsl-analyzer/pull/1251) | 26.12.2026 | fix(cli): survive a closed stdout reader and describe the commands in --help | открыто |
| [#1248](https://github.com/itrous/bsl-analyzer/pull/1248) | 26.12.2026 | fix(ide-diagnostics): find the AutoTest check in the syntax tree | открыто |
| [#1247](https://github.com/itrous/bsl-analyzer/pull/1247) | 26.12.2026 | test(mcp-server): make the rescan hatch test independent of the watch | открыто |
| [#1245](https://github.com/itrous/bsl-analyzer/pull/1245) | 26.12.2026 | fix(sdbl-hir): give an accounting register its period adjustment field | открыто |
| [#1244](https://github.com/itrous/bsl-analyzer/pull/1244) | 26.12.2026 | fix(ide-diagnostics): do not count a negation inside a call argument as a double one | открыто |
| [#1234](https://github.com/itrous/bsl-analyzer/pull/1234) | 25.12.2026 | fix(bsl-platform): give a task its Description attribute | закрыто |
| [#1228](https://github.com/itrous/bsl-analyzer/pull/1228) | 25.12.2026 | fix(mcp-server): find a pattern type's method by its english name alone | закрыто |
| [#1227](https://github.com/itrous/bsl-analyzer/pull/1227) | 25.12.2026 | ci(release): compare the answers of the built program with the previous release | открыто |
| [#1224](https://github.com/itrous/bsl-analyzer/pull/1224) | 25.12.2026 | fix(bsl-analyzer): name the file that blocks a metadata rename | открыто |
| [#1214](https://github.com/itrous/bsl-analyzer/pull/1214) | 25.12.2026 | fix(mcp-server): name a role card as the configuration spells it | закрыто |
| [#1213](https://github.com/itrous/bsl-analyzer/pull/1213) | 25.12.2026 | fix(bsl-platform): accept Неопределено as the notification of ShowMessageBox and ShowValue | закрыто |
| [#1212](https://github.com/itrous/bsl-analyzer/pull/1212) | 24.12.2026 | fix(hir-ty): accept a type list in TypeDescription when added and removed types are omitted | закрыто |
| [#1211](https://github.com/itrous/bsl-analyzer/pull/1211) | 24.12.2026 | fix(ide-diagnostics): treat settings storage event handlers as used | закрыто |
| [#1198](https://github.com/itrous/bsl-analyzer/pull/1198) | 24.12.2026 | fix(project-model): read a JSON config that starts with a byte order mark | закрыто |
| [#1195](https://github.com/itrous/bsl-analyzer/pull/1195) | 24.12.2026 | fix(parser): read an optional join in braces as a join | закрыто |
| [#1194](https://github.com/itrous/bsl-analyzer/pull/1194) | 24.12.2026 | fix(mcp-server): list extension objects in a filtered metadata tree | закрыто |
| [#1190](https://github.com/itrous/bsl-analyzer/pull/1190) | 24.12.2026 | fix(mcp-server): find four metadata kinds under any letter case | закрыто |
| [#1189](https://github.com/itrous/bsl-analyzer/pull/1189) | 24.12.2026 | fix(mcp-server): keep metadata references when an area is named | закрыто |
| [#1188](https://github.com/itrous/bsl-analyzer/pull/1188) | 24.12.2026 | fix(bsl-platform): accept a column name and a stream where the built-in facts lost them | закрыто |
| [#1187](https://github.com/itrous/bsl-analyzer/pull/1187) | 24.12.2026 | fix(bsl-platform): keep the installed help of a platform older than a corrected type | закрыто |
| [#1186](https://github.com/itrous/bsl-analyzer/pull/1186) | 24.12.2026 | fix(hir-ty): keep the type of an object a method returns or Undefined | закрыто |
| [#1185](https://github.com/itrous/bsl-analyzer/pull/1185) | 24.12.2026 | fix(mcp-server): name the owner types when the syntax_help card is over budget | закрыто |
| [#1172](https://github.com/itrous/bsl-analyzer/pull/1172) | 23.12.2026 | fix(sdbl-hir): find an enum value and the attributes of a cast in a query | закрыто |
| [#1171](https://github.com/itrous/bsl-analyzer/pull/1171) | 23.12.2026 | test(conventions): account for the new manifest property names | закрыто |
| [#1169](https://github.com/itrous/bsl-analyzer/pull/1169) | 23.12.2026 | feat(mcp-server): report posting in the document card | закрыто |
| [#1165](https://github.com/itrous/bsl-analyzer/pull/1165) | 23.12.2026 | fix(mcp-server): serve files edited and restored during the build | закрыто |
| [#1158](https://github.com/itrous/bsl-analyzer/pull/1158) | 23.12.2026 | fix(mcp-server): move a common module's node when its body appears or goes | закрыто |
| [#1151](https://github.com/itrous/bsl-analyzer/pull/1151) | 23.12.2026 | fix(mcp-server): drop a pending graph that only a full build can finish | закрыто |
| [#1137](https://github.com/itrous/bsl-analyzer/pull/1137) | 23.12.2026 | test(mcp-server): wait for the settled verdict of a taken-over overlay pass | закрыто |
| [#1136](https://github.com/itrous/bsl-analyzer/pull/1136) | 23.12.2026 | fix(mcp-server): answer the common-module card instead of "not found" | закрыто |
| [#1131](https://github.com/itrous/bsl-analyzer/pull/1131) | 23.12.2026 | test(mcp-server): hold every worker while the fold probe acts | закрыто |
| [#1129](https://github.com/itrous/bsl-analyzer/pull/1129) | 23.12.2026 | fix(bsl-check-executor): recognise a group member caught while exiting | закрыто |
| [#1124](https://github.com/itrous/bsl-analyzer/pull/1124) | 22.12.2026 | fix(hir-def): link code to an object reached through its manager without a call | закрыто |
| [#1123](https://github.com/itrous/bsl-analyzer/pull/1123) | 22.12.2026 | ci: run the Windows-only tests that no job selects | закрыто |
| [#1122](https://github.com/itrous/bsl-analyzer/pull/1122) | 22.12.2026 | fix(parser): report an expression statement that is not a call | закрыто |
| [#1121](https://github.com/itrous/bsl-analyzer/pull/1121) | 22.12.2026 | test(mcp-server,bsl-analyzer): wait for the graph revision and for the session's disk | закрыто |
| [#1120](https://github.com/itrous/bsl-analyzer/pull/1120) | 22.12.2026 | test(mcp-server): repeat a lawful "retry" of the busy base resident | закрыто |
| [#1117](https://github.com/itrous/bsl-analyzer/pull/1117) | 22.12.2026 | test(bsl-analyzer): read a locked daemon log again instead of taking it for empty | закрыто |
| [#1104](https://github.com/itrous/bsl-analyzer/pull/1104) | 22.12.2026 | test(mcp-server): keep the watcher out of the unread retry test | закрыто |
| [#1098](https://github.com/itrous/bsl-analyzer/pull/1098) | 22.12.2026 | ci: split the integration tests into three legs | закрыто |
| [#1093](https://github.com/itrous/bsl-analyzer/pull/1093) | 22.12.2026 | fix(hir-def): report a rollback that is not the first statement of an exception branch | закрыто |
| [#1092](https://github.com/itrous/bsl-analyzer/pull/1092) | 22.12.2026 | fix(hir-def): tell a query from a bare УНИЧТОЖИТЬ and see one behind a keyword-like name | закрыто |
| [#1091](https://github.com/itrous/bsl-analyzer/pull/1091) | 22.12.2026 | fix(hir-def,hir-ty): resolve Common.CommonModule("Name") like its Russian spelling | закрыто |
| [#1090](https://github.com/itrous/bsl-analyzer/pull/1090) | 22.12.2026 | fix(mcp-server): report a part of a long method under the method's own name | закрыто |
| [#1089](https://github.com/itrous/bsl-analyzer/pull/1089) | 22.12.2026 | fix(bsl-metadata): read the data sets inside a composition union | закрыто |
| [#1079](https://github.com/itrous/bsl-analyzer/pull/1079) | 22.12.2026 | refactor(hir-def,ide-diagnostics): drop the dead wiring of MissingCommonModuleMethod | закрыто |
| [#1078](https://github.com/itrous/bsl-analyzer/pull/1078) | 22.12.2026 | fix(hir-ty,ide-diagnostics): keep PlatformMemberNewerThanMinVersion out of a method nothing compiles | закрыто |
| [#1077](https://github.com/itrous/bsl-analyzer/pull/1077) | 22.12.2026 | fix(sdbl-hir): report a computed LIKE pattern, not only a field | закрыто |
