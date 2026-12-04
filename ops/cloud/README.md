# NftService в Yandex Serverless Containers

HTTP API NftService развёртывает GitHub Actions. PostgreSQL хранит данные вне контейнера. UserService доступен по HTTP из контейнера. Publisher — отдельный постоянно работающий процесс: приём HTTP-запроса и доставка события в RabbitMQ не связаны жизненным циклом serverless-инстанса.

## Вариант стенда с одной VM в Yandex Cloud

Файл compose.yaml в этом каталоге поднимает на VM PostgreSQL для каждого сервиса, RabbitMQ, UserService из Docker Hub и publisher из Container Registry. HTTP API NftService остаётся в Serverless Containers.

1. Подготовьте облако и каталог с разрешённым биллингом. Создайте/выберите VPC с подсетями во всех зонах доступности и VM с Docker Compose. Не создавайте ресурсы повторно, если преподаватель выдал готовые.
2. Создайте Container Registry с именем ikbo63-23 (или используйте реестр группы). Создайте сервисный аккаунт CI, авторизованный JSON-ключ которого будет секретом YC_KEYS. Для CI задайте container-registry.images.pusher на реестр, serverless-containers.admin на каталог (workflow включает публичный вызов контейнера), iam.serviceAccounts.user на runtime-аккаунт и vpc.user для выбранной сети. Точные уровни выдачи и дополнительные роли сверяйте с документацией action. Для runtime-аккаунта нужна роль container-registry.images.puller на реестр. Для подключения VPC нужны соответствующие права сети.
3. В GitHub сначала включите переменные DOCKERHUB_ENABLED=true и YC_ENABLED=true, а YC_DEPLOY_ENABLED=false. Запустите workflow. После успешного CI появятся образы с полным SHA коммита.
4. Скопируйте этот каталог на VM. Выполните cp .env.example .env, заполните приватный IP VM, логин, реестр, SHA и три отдельно сгенерированных пароля. Файл .env исключён из Git. Авторизуйте Docker на VM для чтения вашего реестра (например, yc container registry configure-docker с настроенным CLI и правами images.puller). Выполните docker compose pull и docker compose up -d --wait.
5. В security group VM разрешите входящие TCP 5432 и 8001 от служебного диапазона Serverless Containers 198.19.0.0/16 (сверьте актуальный диапазон с документацией). PostgreSQL и UserService привязаны к приватному IP VM. Serverless Containers подключите к той же VPC через YC_NETWORK_ID; проверьте маршрутизацию и исходящие правила. Пароли в данном учебном варианте передаются по приватной сети; для внешней/управляемой БД настройте TLS и доверенный CA.
6. В GitHub задайте YC_NFT_DATABASE_URL=postgresql://nfts:<NFTS_DB_PASSWORD>@<VM_PRIVATE_IP>:5432/nfts и YC_USERS_URL=http://<VM_PRIVATE_IP>:8001. YC_NETWORK_ID — идентификатор VPC, YC_FOLDER_ID — каталога, YC_SA_ID — runtime-сервисного аккаунта. YC_CONTAINER_NAME должен начинаться с фамилии, например savvin-nfts. Ключ YC_KEYS относится к CI-аккаунту.
7. Переключите YC_DEPLOY_ENABLED=true и запустите workflow ещё раз с тем же main. Action создаст контейнер при отсутствии и новую HTTP-ревизию с 1 vCPU, 512 МБ и тайм-аутом 30 с. URL возьмите из консоли Serverless Containers.
8. На VM создайте тестового владельца: curl -X POST http://<VM_PRIVATE_IP>:8001/api/v1/users -H 'Content-Type: application/json' -d '{"email":"cloud-demo@example.org","display_name":"Cloud Demo"}'. Возьмите id. С хоста проверьте GET <CONTAINER_URL>/health и POST <CONTAINER_URL>/api/v1/nfts с owner_id, title, metadata_uri. Ожидается 201. В outbox должна появиться sent=true, в RabbitMQ — событие nft.created.
9. Сохраните скриншоты успешных jobs, образа Docker Hub, образа Yandex Registry, ревизии контейнера, HTTP 201 и события. Они нужны для подтверждения реального развёртывания.

При последующих изменениях publisher на VM обновляется отдельно: измените IMAGE_TAG на новый SHA, затем docker compose pull && docker compose up -d. Эта операция не автоматизирована конвейером, поскольку задание требует CD именно HTTP API второго сервиса.

Вместо VM можно использовать выданные преподавателем PostgreSQL и адрес UserService: измените только секреты подключения, обеспечьте доступность из VPC и отдельно запустите publisher. Не используйте устаревшие публичные реквизиты БД из методички.

Публичный доступ к HTTP API включён в workflow для демонстрации задания. Ключи и пароли задавайте через Secrets; не присылайте их в чат и не сохраняйте в репозитории. Для остановки учебного окружения удалите/остановите облачную ревизию и VM после сохранения доказательств, если они больше не нужны. Не удаляйте выданные группе ресурсы.

Документация: https://github.com/yc-actions/yc-sls-container-deploy#permissions ; https://yandex.cloud/en/docs/serverless-containers/concepts/networking ; https://yandex.cloud/en/docs/serverless-containers/concepts/runtime
