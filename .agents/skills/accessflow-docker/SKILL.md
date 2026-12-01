---
name: accessflow-docker
description: Настраивать, запускать и диагностировать Docker Compose для ERPNext, Activepieces и Mock Server в проекте AccessFlow.
---

# Docker в AccessFlow

- Начни с [Docker-окружения](../../../docs/docker.md), затем открой затронутые файлы. Основные `docker-compose.yml`, `makefile`, `env.example`, `.env` и файлы исключений находятся в корне после реализации стека. Dockerfile, дополнительные настройки и скрипты храни в `docker/`.
- Сверяй версии и топологию по конфигурации и официальным руководствам соответствующих версий. Различай подстановку Compose, окружение контейнера, внутреннее имя сервиса и внешний HTTPS-адрес. Проверяй наличие `.env` и обязательных ключей без вывода секретов.
- После изменения проверь синтаксис через `docker compose config --quiet`, готовность затронутых сервисов и прикладную проверку. Для сборки, инициализации и миграций проверь чистый запуск и безопасный повтор. При диагностике начни со статуса сервисов и журналов нужного компонента.
- Учитывай сохранение томов при штатном запуске и перезапуске. Обновляй документацию с проверенными командами, версиями, путями и ожидаемым результатом.

[Frappe Docker](https://github.com/frappe/frappe_docker) · [Activepieces Docker Compose](https://www.activepieces.com/docs/install/options/docker-compose) · [Docker Compose](https://docs.docker.com/compose/)
