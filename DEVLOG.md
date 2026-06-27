# prosc Dev Log — Адаптация под dev-ветку x16-PRos

**Дата сессии:** 2026-06-27  
**Цель:** Расширить компилятор prosc под возможности dev-ветки x16-PRos и довести
языковое подмножество C до уровня, пригодного для написания нетривиальных программ.

---

## Состояние до сессии

Базовый компилятор (коммиты `6a0420a`–`a1f689c`) поддерживал:

- Типы: `int` (16-бит), `char`, `void`, `unsigned`, указатели, массивы
- Управляющие конструкции: `if/else`, `while`, `for`, `break`, `continue`, `return`
- Операторы: арифметика, побитовые, сравнения, `&&`/`||`, `++`/`--`, тернарный `?:`,
  составные присваивания `+=`…`>>=`
- Препроцессор: только `#define NAME value` (числовые константы)
- Вывод: только `.BIN` (лимит 32 КБ, загрузка в `0x1000:0x8000`)
- Runtime API: 25 функций (вывод текста, FS, время, графика VGA 0x13, клавиатура)

---

## Реализовано в сессии

### Коммит `1a2f8f3` — Расширения языка: control flow + type system

**Новые конструкции управляющего потока:**

#### `do-while`
```c
do { body; } while (cond);
```
- AST: `DoWhileStmt(body, cond)`
- Codegen: метка начала → тело → `jnz` обратно
- `break`/`continue` работают через стек `_loops`

#### `switch / case / default`
```c
switch (expr) { case 1: ...; case 2: ...; default: ...; }
```
- AST: `SwitchStmt(expr, cases)` + `CaseClause(value|None)`
- Codegen: значение в `CX`, затем `cmp cx, ax` / `je __LN` для каждого case,
  `jmp default` или конец, тела последовательно (fall-through поддерживается)
- `break` уходит в метку конца через `_loops`

#### `goto` + метки
```c
loop: if (i < n) goto loop;
```
- AST: `GotoStmt(label)`, `LabelStmt(label, stmt)`
- Codegen: `jmp __UL_name`, `__UL_name:`
- Детекция `IDENT COLON` в `_stmt()`

**Новые типы и объявления:**

#### `enum`
```c
enum Color { RED, GREEN=5, BLUE };
int c = GREEN;  // → mov ax, 5
```
- Ключевое слово `KW_ENUM` в лексере
- `enum_consts: dict[str,int]` в парсере
- Разворачивается в `IntLit` в `_primary()` — compile-time константа

#### `struct` / `union`
```c
struct Point { int x; int y; };
struct Point p;
p.x = 10;  p.y = 20;
int *ptr = &p.y;  // offset 2
```
- `CType.base = 'struct'` или `'union'`, `CType.struct_name` — имя
- `Codegen.struct_defs: dict[str, list[tuple[str, CType]]]` — реестр полей
- `_struct_sizeof(name)` — packed, без выравнивания (sum of field sizes)
- `_field_offset(struct_name, field_name) -> (offset, CType)`
- Глобальный struct: `_name: times N db 0`
- Локальный struct: `sub sp, N` в прологе функции
- Вложенные struct: рекурсивный `_struct_sizeof`

#### Доступ к полям: `.` и `->`
- AST: `FieldAccess(obj, field_name)`
- `.` → `FieldAccess(expr, field)`
- `->` → `FieldAccess(Deref(expr), field)` (эквивалент `(*ptr).field`)
- Codegen `_lvalue_addr(FieldAccess)`: вычисляет `base_addr + field_offset` → `BX`

#### `typedef`
```c
typedef int Score;
typedef struct Node { int val; int next; } Node;
```
- `parser.typedefs: dict[str, CType]`
- `_type()` проверяет `typedefs` перед ошибкой
- `typedef struct { ... } Name` регистрирует struct + alias

#### `sizeof` оператор
```c
int sz = sizeof(struct Point);  // → mov ax, 4  (compile-time)
int n  = sizeof(int);           // → mov ax, 2
```
- AST: `SizeofExpr(operand)` (CType или выражение)
- Ключевое слово `KW_SIZEOF` в лексере
- Codegen: фолдится в константу, код операнда **не эмитируется**
- Struct sizeof разрешается через `_struct_sizeof()`

#### Указатели на функции
```c
int (*fp)(int, int) = add;
int r = fp(3, 4);        // → call bx
int s = apply(mul, 3);   // → mov ax, _mul (адрес)
```
- `CType.is_fnptr`, `fn_ret`, `fn_params`
- `sizeof(fnptr) = 2` (near 16-bit offset)
- Парсинг `ret (*name)(params)` в `_top_decl` и `_local_decl`
- Codegen `_emit_call`: если имя — переменная с `is_fnptr` → `mov bx, [var]` + `call bx`
- AST: `IndirectCall(ptr_expr, args)` для `(*fp)(args)` из `_postfix`

**Исправленный баг (pre-existing):**  
В трёх местах (`_top_decl`, `_param`, `_local_decl`) try-блоки для fnptr-синтаксиса
не восстанавливали `pos` при неуспехе → ломали обычные декларации `int x`. Исправлено.

---

### Коммит `077dd0e` — Препроцессор: `#ifdef` / `#ifndef`

**Новый файл:** `src/preprocessor.py`

```c
#define DEBUG
#ifdef DEBUG
    int dbg = 1;
#else
    int dbg = 0;
#endif
```

- Функция `preprocess(src: str) -> str` — проход по строкам до токенизации
- Поддержка: `#define NAME` (флаг без значения), `#ifdef`, `#ifndef`, `#else`, `#endif`
- Вложенность через стек условий
- `#define NAME value` — **пропускается в лексер без изменений** (числовые константы
  обрабатывает существующий механизм `defines` в `lexer.py`)
- Подключён в `prosc` CLI перед `tokenize()`

**Инициализаторы массивов `{1, 2, 3}`:**
```c
int primes[5] = {2, 3, 5, 7, 11};  // → _primes: dw 2, 3, 5, 7, 11
char msg[] = {'H','i',0};           // размер автоматически = 3
```
- AST: `InitList(items: list)`
- Parser `_init_value()`: рекурсивный парсинг `{expr, expr, ...}`
- Авто-размер: если `array_sizes[0] == 0` → `len(items)`
- Codegen global: `dw val, val, ...` или `db val, val, ...`
- Codegen local: поэлементные `mov [bp+off+i*esz], ax/al`

---

### Коммит `6ea10eb` — Runtime API: dev-ветка x16-PRos

**Файлы:** `runtime/pros_runtime.asm` (+450 строк), `include/pros.h` (+46 строк)

Итого функций в runtime: **64** (было 25).

#### INT 0x21 — Output API (новое)
| Функция C | INT | Описание |
|-----------|-----|----------|
| `pros_get_date(cent,year,month,day)` | 0x21/0x0B | Системная дата из RTC |

#### INT 0x22 — File System API (dev-ветка)
| Функция C | INT | Описание |
|-----------|-----|----------|
| `pros_ftouch(name)` | 0x22/0x05 | Создать пустой файл |
| `pros_frename(old, new)` | 0x22/0x07 | Переименовать файл |
| `pros_chdir(name)` | 0x22/0x09 | Перейти в директорию |
| `pros_chdir_parent()` | 0x22/0x0A | Перейти в родительскую директорию |
| `pros_mkdir(name)` | 0x22/0x0B | Создать директорию |
| `pros_rmdir(name)` | 0x22/0x0C | Удалить директорию |
| `pros_isdir(name)` | 0x22/0x0D | Проверить — является ли директорией |
| `pros_save_dir()` | 0x22/0x0E | Сохранить текущий путь |
| `pros_restore_dir()` | 0x22/0x0F | Восстановить сохранённый путь |
| `pros_fload_huge(name, seg, off)` | 0x22/0x10 | Загрузить файл > 32 КБ в seg:off |
| `pros_fwrite_huge(name, seg, off, size)` | 0x22/0x13 | Записать файл > 32 КБ |
| `pros_getdrive()` | 0x22/0x14 | Текущая буква диска |

#### INT 0x23 — System API (полностью новый в dev)
| Функция C | INT | Описание |
|-----------|-----|----------|
| `pros_sys_version()` | 0x23/0x00 | Версия API (0x0001) |
| `pros_malloc(bytes)` | 0x23/0x01 | Выделить память из heap (возвращает **сегмент**) |
| `pros_free(seg)` | 0x23/0x02 | Освободить сегмент |
| `pros_freemem()` | 0x23/0x03 | Свободная память в байтах |
| `pros_far_read(seg,off,dst,n)` | helper | Скопировать из far-памяти в текущий DS |
| `pros_far_write(seg,off,src,n)` | helper | Скопировать из текущего DS в far-память |
| `pros_exec_ple(name)` | 0x23/0x10 | Запустить PLE-программу |
| `pros_exec_ple_bg(name)` | 0x23/0x11 | Запустить PLE в фоне |
| `pros_task_exit()` | 0x23/0x12 | Завершить текущую задачу |
| `pros_yield()` | 0x23/0x13 | Передать управление планировщику |
| `pros_sleep(ticks)` | 0x23/0x14 | Спать N тиков (~55 мс каждый) |
| `pros_task_id()` | 0x23/0x15 | ID текущей задачи |
| `pros_getkey_yield()` | 0x23/0x16 | Блокирующий ввод с yield |
| `pros_kill_task(id)` | 0x23/0x18 | Убить задачу по ID |
| `pros_mouse_state(x,y,btn)` | 0x23/0x20 | Позиция и кнопки мыши |
| `pros_mouse_hide()` | 0x23/0x22 | Скрыть курсор мыши |
| `pros_mouse_show()` | 0x23/0x23 | Показать курсор мыши |
| `pros_mouse_enable(flag)` | 0x23/0x24 | Включить/отключить мышь |
| `pros_mouse_drag(flag)` | 0x23/0x25 | Режим drag-select |

**Важное замечание по `pros_malloc`:**  
Возвращает **сегментный адрес** (число), не near-указатель в текущем DS.
Для работы с выделенной памятью используй `pros_far_read`/`pros_far_write`.
Heap: сегменты `0x3000`–`0xA000` (~448 КБ), до 32 блоков одновременно.

---

### Коммит `2b61f57` — Тип `long` (32-бит)

**Модель хранения: DX:AX**  
Стандартная 8086/286-совместимая модель. DX = старшие 16 бит, AX = младшие.

```c
long factorial(int n) {
    long r = 1;
    int i;
    for (i = 2; i <= n; i++) r = r * i;
    return r;
}
```

**Изменения:**
- `CType.base = 'long'`, `sizeof('long') = 4`
- Ключевое слово `KW_LONG`, поддержка `long` и `long int`
- Локальная `long`: 4 байта на стеке (`[bp+off]`=lo, `[bp+off+2]`=hi)
- Глобальная `long`: `dd value`
- Параметр `long`: 4 байта (push DX + push AX при вызове)
- Возврат `long`: DX:AX

**Арифметика:**
| Операция | Реализация |
|----------|-----------|
| `long + long` | `add ax,bx` + `adc dx,cx` |
| `long - long` | `sub ax,bx` + `sbb dx,cx` |
| `long * int` | `imul bx` (16×16→32 в DX:AX) |
| `long / int` | `idiv bx` (32÷16, DX:AX → AX=quot, DX=rem) |
| `long << n` | `shld dx,ax,cl` + `shl ax,cl` |
| `long >> n` | `sar dx,cl` + `shrd ax,dx,cl` |
| Сравнение | `cmp dx,cx` (hi) + `cmp ax,bx` (lo) |
| `int → long` | `cwd` (sign-extend AX → DX:AX) |

**Новый файл: `runtime/pros_ple_runtime.asm`**  
PLE-вариант runtime с entry point `_ple_entry`:
- Устанавливает `CS=DS=ES=SS`, `SP=0xFFFE`
- Вызывает `_main`
- Завершение через `INT 0x23 AH=0x12` (terminate task), `retf` — fallback
- Нет сохранения/восстановления kernel stack

**PLE выходной формат (`--ple` флаг):**
```sh
./prosc myprog.c --ple -o myprog.ple --desc "My App" --author "dev"
```
- `Codegen.generate_ple()` — генерирует NASM с секциями
- Секции: `.plehdr` (64 байта заголовка + 4096 байт логотипа), `.pletbl` (load table),
  `.pleseg_code` (код + данные, vstart=0)
- Magic: `b'PLE\x01'` (флаг `NO_SPLASH`)
- Лимит: один сегмент до 64 КБ (против 32 КБ у BIN)
- `__ple_code_size equ __ple_seg_end` — размер сегмента вычисляется NASM

---

## Структура компилятора после сессии

```
compiler/
├── prosc                    # CLI (--ple, --desc, --author, --asm, -v)
├── src/
│   ├── ast_nodes.py         # 242 строк — AST узлы + CType
│   ├── lexer.py             # 215 строк — токенизатор
│   ├── parser.py            # 808 строк — парсер C
│   ├── codegen.py           # 955 строк — генератор 16-bit NASM
│   └── preprocessor.py      # 64 строки  — #ifdef/#ifndef/#else
├── runtime/
│   ├── pros_runtime.asm     # 1054 строк — BIN runtime (64 функции)
│   └── pros_ple_runtime.asm # 598 строк  — PLE runtime
└── include/
    └── pros.h               # 121 строка  — C-объявления всех API
```

**Итого: 4057 строк** (было ~1100 до сессии).

---

## Ограничения на момент исходной сессии (исторические)

| Область | Ограничение |
|---------|-------------|
| `long` | `long × long` и `long / long` не поддержаны |
| `long` | Нет `unsigned long` |
| PLE | Только один сегмент (до 64 КБ кода+данных) |
| PLE | Логотип всегда нулевой (нет `--logo` флага) |
| malloc | Возвращает сегмент, не near-указатель — нужны far-helper'ы |
| #include | Нет настоящего path-поиска (`-I` флаг) |
| typedef | Нет `typedef` для function pointer типов |
| struct | Нет инициализаторов структур `= {.x=1, .y=2}` |
| Многофайловость | Нет линковщика — только single-TU через `#include` инлайнинг |

---

## Исходный backlog (закрыт в секции «Завершение backlog адаптации» ниже)

- **Ф4 многосегментный PLE**: несколько `.pleseg_N` секций, cross-segment ссылки
- **Фаза 1 доп.**: `pros_flist` (листинг директории), `pros_query_task`
- **`long × long`**: полная 32×32 арифметика через составные операции
- **`-I` флаг**: поиск заголовков в нескольких директориях
- **Структурные инициализаторы**: `struct Point p = {10, 20};`

---

## Стабилизация рабочего дерева после сессии

При объединении незакоммиченной PLE-генерации с коммитом `2b61f57` рабочая
копия `src/codegen.py` оказалась основана на версии до поддержки `long`.
В результате PLE присутствовал, но 32-битная генерация была локально удалена.

Исправлено:

- PLE-генератор перенесён поверх актуального codegen с моделью `DX:AX`;
- `runtime/pros_ple_runtime.asm` исключён из правила `.gitignore` для `*.asm`;
- PLE runtime синхронизирован со всеми API-обёртками BIN runtime;
- исправлена генерация пустых полей `description` и `author` в PLE-заголовке;
- исправлен ABI вызовов: `int`, передаваемый в формальный параметр `long`,
  расширяется до `DX:AX` и занимает четыре байта стека;
- литералы больше `0xFFFF` типизируются как `long`;
- добавлены автоматические регрессионные тесты языка, `long` и структуры PLE.

Проверено: все 9 примеров собираются в BIN и PLE; целевые regression-тесты
проходят командой `python3 -m unittest discover -s tests -v`.

---

## Завершение backlog адаптации

Реализованы оставшиеся задачи компилятора:

- полные операции `long × long`, signed/unsigned `long / long` и `%` через
  runtime-helper'ы с результатом в `DX:AX`;
- `unsigned long`: zero-extension, unsigned compare/divide и логический `>>`;
- корректные преобразования `int ↔ long` для аргументов, возвратов,
  присваиваний, cast и aggregate initializer;
- `typedef int (*Callback)(...)` и использование alias для локальных,
  глобальных переменных и параметров;
- рекурсивный `#include`, quoted/angle-bracket поиск и повторяемый `-I`;
- позиционные инициализаторы struct/union, вложенные aggregate и нулевое
  заполнение пропущенных элементов;
- корректные размер и смещения union;
- двухсегментный PLE: отдельные code и data load-table entries, `CS=SS` для
  code/stack и `DS=ES` для данных;
- `--logo` для PLE, лимит 4096 raw bytes;
- контроль лимитов: 60 КБ code + 4 КБ stack, 64 КБ data и 128 КБ arena;
- runtime API `pros_flist`, `pros_query_task` и `pros_task_name`.

Актуальные ограничения:

- нет линковщика и separate compilation — заголовки только инлайнятся;
- нет designated initializers вида `{.x = 1}`;
- препроцессор не реализует function-like macros и произвольные `#if`;
- PLE разделяется на два сегмента (code/data), произвольная memory model с
  дополнительными far-сегментами не реализована;
- `pros_malloc` возвращает segment address, доступ через far-helper'ы.
