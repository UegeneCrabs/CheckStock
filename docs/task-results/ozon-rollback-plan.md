# Возврат предыдущей версии

| Проверка на копии | Результат |
| --- | --- |
| restore-probe | {"equal": true, "restored_digest": "a1d6041b4a84101a948f49cf8e741f4f", "restored_operations": 0, "restored_rows": 1, "source_digest": "a1d6041b4a84101a948f49cf8e741f4f", "source_rows": 1} |
| rollback-new-read | {"before_status": 200, "enabled": false, "is_written": true, "sha": "e45349c51c2dabdadad810f780aa42223bef2c9ed5a99202ef90ddee0698c407", "status": 200} |
| rollback-new-write | {"before_status": 200, "enabled": false, "is_written": true, "sha": "e45349c51c2dabdadad810f780aa42223bef2c9ed5a99202ef90ddee0698c407", "status": 200, "write_status": 200} |
| rollback-old-read | {"before_status": 200, "enabled": false, "is_written": true, "sha": "e45349c51c2dabdadad810f780aa42223bef2c9ed5a99202ef90ddee0698c407", "status": 200} |
| rollback-price-ledger | {"new": {"external_mock_writes": 0, "ledger_rows_for_uuid": 1, "observations": [{"state": "checking", "status": 200, "step": "check-same-uuid"}]}, "old": {"external_mock_writes": 0, "ledger_rows_for_uuid": 1, "observations": [{"state": "checking", "status": 200, "step": "check-same-uuid"}]}, "prepare": {"external_mock_writes": 0, "ledger_rows_for_uuid": 1, "observations": [{"state": "prepared", "status": 200, "step": "preview"}, {"state": "checking", "status": 200, "step": "confirm"}]}} |

1. Определить момент переключения, образ и контрольную сумму прежнего кода, текущие версии БД и рекламного файла. Снять трафик с новых писателей. Дождаться коммита операций или корректной отмены. Прежде чем останавливать исполнителя цен, сохранить список неопределённых UUID и sent_at.
2. При совместимой схеме оставить её на месте и вернуть старый образ на ту же актуальную БД. Сначала проверить доступ и запись, сделанную после обновления. Проверка стенда записывает настройку графика отдельного менеджера, читает её старым и новым приложением, сравнивает хеш. Сам перезапуск backend очищает только внутрипроцессные кеши.
3. Восстановление старого снимка поверх работающей БД теряет более поздние записи. Если откат приложения не помогает, восстановить копию в отдельный экземпляр, перенести подтверждённые записи после точки копии через WAL/PITR либо согласованный экспорт, сверить журнал цен и финансов. Лишь после сверки переключать БД по разрешению владельца. Тест выборочного восстановления настроек не заменяет полную репетицию production PITR.
4. Для каждой операции sent_at без подтверждения выполнить Check по прежнему UUID, сверить фактическую цену у площадки. Возврат старой версии сам по себе не даёт разрешения посылать цены повторно. Возобновить загрузки с проверенного курсора, проверить marker, новую ревизию и дату закрытия. Прогреть популярный период и сравнить данные между менеджерами.
5. Остановить откат при расхождении после переноса записей или отсутствии совместимости старого писателя. Сохранить оба экземпляра и журнал для разбора. Сведения о восстановлении стендовой копии приведены в [отчёте по миграциям](ozon-postgresql-migrations-stage20.md).

## Журнал цены после отката и восстановления

{"new": {"external_mock_writes": 0, "ledger_rows_for_uuid": 1, "observations": [{"state": "checking", "status": 200, "step": "check-same-uuid"}]}, "old": {"external_mock_writes": 0, "ledger_rows_for_uuid": 1, "observations": [{"state": "checking", "status": 200, "step": "check-same-uuid"}]}, "prepare": {"external_mock_writes": 0, "ledger_rows_for_uuid": 1, "observations": [{"state": "prepared", "status": 200, "step": "preview"}, {"state": "checking", "status": 200, "step": "confirm"}]}}

Сверка записей после pg_dump и pg_restore в отдельную БД — {"equal": true, "hash_after": "9607a0b699cdf23c879d8e8658f456b7", "hash_before": "9607a0b699cdf23c879d8e8658f456b7", "rows_after": 2, "rows_before": 2}. Проверка нулевого количества внешних вызовов при повторе значима только при подтверждённой первой отправке. Все внешние вызовы этой серии обрабатывались MockTransport внутри закрытого стенда.
