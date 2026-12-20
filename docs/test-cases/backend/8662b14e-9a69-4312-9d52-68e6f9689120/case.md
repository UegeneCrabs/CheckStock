---
allureid: 8662b14e-9a69-4312-9d52-68e6f9689120
task: codex/type-policy-check
type: manual
---

# Аргументы подключения PostgreSQL для SQLAlchemy

[Совместимость и проверка](../../../tasks/codex/type-policy-check/plan.md#совместимость-и-проверка) · [Краткие сценарии](../../../tasks/codex/type-policy-check/test-cases.md#покрытие-запрещённых-типов-в-сигнатурах)

## Предусловия

Исходный и исправленный снимки `AsyncDatabase`. Подменить `settings` в модуле `app.infrastructure.async_database` копией с `async_postgres_command_timeout=11` и заменить `create_async_engine` тестовым приёмником с `dialect.name="postgresql"`. Подключение к PostgreSQL не требуется.

## Входные данные

Тестовый DSN `postgresql://test@localhost/example`. Варианты параметров URL и ожидаемые дополнения к `connect_args`.

| Параметры URL | Дополнения к `connect_args` |
| --- | --- |
| Параметры отсутствуют | Пусто |
| `?connect_timeout=3&application_name=Check%20Stock` | `timeout=3.0` и `server_settings={"application_name": "Check Stock"}` |
| `?connect_timeout=0` и `?connect_timeout=-2` | `timeout=None` |
| `?connect_timeout=3&connect_timeout=4` | `ValueError("PostgreSQL connect_timeout must be a single integer")` |

## Шаги

1. Для каждого URL создать `AsyncDatabase(url=...)` и записать аргументы обоих вызовов `create_async_engine` или исключение.
2. Повторить для исправленного снимка и сравнить типы и значения переданных аргументов.

## Ожидаемый результат

У основного двигателя и двигателя блокировок одинаковый `dsn` без разобранных параметров, а также дополнения из таблицы. `command_timeout=11` передаётся только основному двигателю. При повторном `connect_timeout` сохраняется указанная ошибка до вызова `create_async_engine`. Значения и ошибки совпадают в двух снимках.
