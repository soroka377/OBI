# Как поставить бота на сервер, чтобы он работал всегда

Ноутбук можно выключать: бот живёт на сервере — компьютере в интернете, который не выключается.

**Важно:** с одним токеном бот может работать только в одном месте. Когда бот запущен на сервере — на ноутбуке `python bot.py` не запускайте (будет ошибка 409 Conflict). Консольный режим `--console` запускать можно.

## 1. Арендовать сервер

- Любой хостинг с VPS, система **Ubuntu 24.04**, самый дешёвый тариф (1 ядро, 1 ГБ памяти) — 3–5 $ в месяц.
- Если GigaChat с сервера не отвечает (`python llm.py` пишет «нет связи»), возьмите сервер в России: API Сбера может быть недоступен из других стран.
- После оплаты хостинг пришлёт **IP-адрес** и **пароль root**.

## 2. Подключиться

На Windows откройте «Терминал» (или PowerShell):
```
ssh root@IP_АДРЕС
```
Введите пароль (при вводе он не отображается — это нормально).

## 3. Подготовить сервер (один раз)

```
apt update && apt install -y python3-venv git
adduser --disabled-password --gecos "" yasen
su - yasen
```
Теперь вы работаете как пользователь `yasen`.

## 4. Дать серверу доступ к репозиторию

Репозиторий закрытый. Создаём ключ, который даёт серверу право **только читать** этот репозиторий:
```
ssh-keygen -t ed25519 -N "" -f ~/.ssh/id_ed25519
cat ~/.ssh/id_ed25519.pub
```
Скопируйте строку, которую покажет `cat`. На GitHub: репозиторий → **Settings → Deploy keys → Add deploy key** → вставьте, галочку «Allow write access» **не ставьте** → Add key.

## 5. Скачать бота и установить

```
git clone git@github.com:soroka377/OBI.git yasen-agent
cd yasen-agent
python3 -m venv venv
venv/bin/pip install -r requirements.txt
```
(на вопрос «Are you sure you want to continue connecting» ответьте `yes`)

## 6. Ключи

```
cp .env.example .env
nano .env
```
Впишите `BOT_TOKEN`, `ADMIN_ID`, `GIGACHAT_CREDENTIALS`. Сохранить: Ctrl+O, Enter, выйти: Ctrl+X.
```
chmod 600 .env
venv/bin/python llm.py
```
Последняя команда проверяет GigaChat. Если ошибка SSL — скачайте сертификат:
```
wget -O russian_trusted_root_ca.cer https://gu-st.ru/content/Other/doc/russian_trusted_root_ca.cer
```
и впишите в `.env`: `GIGACHAT_CA_BUNDLE=russian_trusted_root_ca.cer`. Если ссылка не работает — возьмите файл на gosuslugi.ru/crt.

## 7. Включить автозапуск

```
exit
cp /home/yasen/yasen-agent/deploy/yasen.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now yasen
systemctl status yasen
```
Должно быть `active (running)`. Напишите боту в Telegram — он ответит.

## Полезные команды (от root)

| Что | Команда |
|---|---|
| Что бот пишет в консоль | `journalctl -u yasen -f` (выход — Ctrl+C) |
| Перезапустить | `systemctl restart yasen` |
| Остановить | `systemctl stop yasen` |
| Обновить код после `git push` | `su - yasen -c "cd yasen-agent && git pull"` и `systemctl restart yasen` |
| Скачать журнал на свой компьютер (выполнять на компьютере) | `scp root@IP_АДРЕС:/home/yasen/yasen-agent/journal.jsonl .` |
