# SSClash Legacy Build — v0.1 (TEST)

18 декабря 2026 г. • для GL-MT3000 / WH3000 Pro / GL-MT6000, OpenWrt/ImmortalWrt 24.10 + firewall4/nftables.

## Назначение
Классическая SSClash (не SSClash-Go). Базовый официальный релиз 4.7.1-r1, коммит
`4ee3075ad2b77b524e27b2444299635cddb30f9b`.
Выход: `luci-app-ssclash_4.7.1-r2_all.ipk`, версия проекта v0.1 TEST.

В GitHub Actions скачивается официальный IPK, проверяется его опубликованный SHA256,
затем изменяются только rulesets.js, добавляется диагностический скрипт и обновляются
служебные поля пакета. Упаковка производится без SDK и компиляции ядра.
Сохраняются исходные зависимости, conffiles, maintainer scripts, права и остальные файлы.
Архив исходников с сохранённой лицензией GPL-2.0 формируется из указанного коммита;
исходный rulesets.js сверяется с IPK.

## Содержание v0.1
- После Save локального списка LuCI автоматически вызывает REST API Mihomo:
  GET /providers/rules и PUT /providers/rules/<имя>.
- В первой тестовой версии обновляются **все активные локальные File rule-providers**:
  API не гарантирует наличие пути файла в метаданных. HTTP, Inline/Compatible,
  proxy-providers не обновляются. Не происходит полного reload/restart Mihomo.
  Если сохранённый список не прописан в rule-providers, обновление остальных
  не заставит его участвовать в правилах.
- До трёх одновременно выполняемых обновлений; 2 секунды на соединение,
  5 секунд на запрос, 20 секунд — срок запуска новых запросов. Отдельный статус
  успеха, ошибок и пропущенных провайдеров. Сохранённый файл не удаляется,
  даже если API недоступен. Новые уведомления пока на английском.
- API доступен только через loopback HTTP/HTTPS. Поддерживаются стандартные
  external-controller, external-controller-tls, secret в простом YAML.
  При TLS-only разрешён самоподписанный сертификат на loopback (как в upstream).
  Если API привязан исключительно к LAN-IP, Unix socket, используются YAML aliases,
  нестандартные многострочные значения и т.п., сохранение работает, но live update
  может не выполняться. Секрет не записывается в журнал/результат диагностики.
- Добавлен /usr/sbin/ssclash-diagnostics: чтение версий, безопасных флагов,
  счётчиков nftables/маршрутов, DNS A/AAAA и curl -4/-6. Не меняет настройки.
  Сетевые пробы обращаются к указанному публичному домену.
- **НЕТ изменений** в clash-rules, dnsmasq, TUN/MIXED, policy routing, режиме
  IPv6/IPv4, настройках глобального DNS, hotplug, ядре Mihomo.
  Это диагностический этап и исправление обновления локальных правил.
  Полноценный IPv6 — отдельный этап.

## 1. Загрузка проекта в GitHub

Репозиторий пользователя: ssclash-legacy-build. Архив содержит структуру корня,
включая скрытый каталог .github. Распаковать архив в отдельную папку.

В Git Bash (MSYS2/UCRT64 тоже подходит, если git доступен):
```bash
git clone https://github.com/<ВАШ_ЛОГИН>/ssclash-legacy-build.git
cd ssclash-legacy-build
```
Если репозиторий пустой, clone выдаст предупреждение — это нормально.
Скопировать **всё содержимое** распакованного архива в этот каталог, не заменяя .git.
Убедиться, что .github/workflows/build.yml находится в корне репозитория.
```bash
git add .
git status
git commit -m "SSClash Legacy v0.1 TEST: local rule refresh and diagnostics"
git branch -M main
git push -u origin main
```
Если GitHub запрашивает авторизацию, использовать обычную авторизацию GitHub
(Git Credential Manager/SSH), не передавать токены в чат.
При непустом удалённом репозитории работать поверх него, без force push.
Workflow стартует при первом push в main. Также доступен Actions →
SSClash Legacy v0.1 → Run workflow. Не запускайте второй раз, пока первый работает.

## 2. Артефакты

После успешного завершения в Actions → конкретный run → Artifacts:
SSClash-Legacy-v0.1-IPK.zip.

Внутри будут:
- luci-app-ssclash_4.7.1-r2_all.ipk
- SHA256SUMS
- build-info.json — точная информация об исходной основе и хэше
- rulesets.js.diff — изменения редактора
- ssclash-diagnostics — скрипт можно запустить и до установки IPK
- SSClash-4.7.1-r2-source.tar.gz — соответствующие исходники под GPL
- README.md

Время ориентировочно 1–3 минуты, зависит от GitHub. Это упаковка,
а не сборка Linux. Если workflow упадёт, не пытайтесь ставить промежуточный
файл: передайте лог и название шага. Не снимайте проверки SHA256/исходников.

Проверка контрольных сумм в распакованном artifact на ПК:
```bash
sha256sum -c SHA256SUMS
```

## 3. Первичная диагностика ДО обновления

Начать с WH3000 Pro. LAN-подключение/доступ по SSH обязателен;
не выполняйте обновление через туннель, зависящий от SSClash.
Загрузите ssclash-diagnostics в /tmp на роутере:
```sh
sh /tmp/ssclash-diagnostics > /tmp/ssclash-before-ipv4.txt
```
Сначала снять диагностический результат при текущем рабочем WAN IPv4.
Потом с теми же настройками SSClash, но WAN IPv6 включён (если можно
безопасно вернуть прежнюю WAN-конфигурацию):
```sh
sh /tmp/ssclash-diagnostics > /tmp/ssclash-before-ipv6.txt
```
Тестовый домен по умолчанию example.com; можно указать другой публичный домен:
`sh /tmp/ssclash-diagnostics example.org`.
Отчёт не печатает конфиг и подписки. Перед отправкой проверьте его содержимое.
Не отправляйте полный config.yaml, secret, URL подписок и бэкап.

## 4. Резервная копия

Скачайте оригинальный пакет 4.7.1-r1 заранее:
https://github.com/zerolabnet/SSClash/releases/download/v4.7.1/luci-app-ssclash_4.7.1-r1_all.ipk

На роутере:
```sh
opkg list-installed | grep -E '^(luci-app-ssclash|kmod-nft-tproxy|kmod-tun|curl|dnsmasq)'
opkg status luci-app-ssclash
/opt/clash/bin/clash -v
df -h /tmp /overlay
du -sh /opt/clash
```
Проверьте свободную память/место. Сохраните настройки, локальные списки
и по возможности весь /opt/clash (символические ссылки не разыменовываются).
```sh
umask 077
tar -czf /tmp/ssclash-backup-v01.tar.gz -C / opt/clash
tar -tzf /tmp/ssclash-backup-v01.tar.gz | head
sha256sum /opt/clash/config.yaml /opt/clash/bin/clash
```
Скопируйте бэкап на ПК через SSH/SCP/WinSCP до продолжения.
Бэкап содержит приватные параметры доступа; не публикуйте его.
Пакет не заменяет установленный Mihomo, но штатный postrm старого пакета
может удалить временные кэши /tmp/clash. При перезапуске они будут скачаны
заново. Не удалять и не очищать /opt/clash вручную.

## 5. Установка на WH3000 Pro

Загрузите проверенные original и custom IPK в /tmp. Убедитесь, что
установлена версия 4.7.1-r1. Если другая — сначала пришлите ее версию.
Остановка/запуск прервут активные проксированные соединения.

```sh
/etc/init.d/clash stop
opkg install /tmp/luci-app-ssclash_4.7.1-r2_all.ipk
```
Проверить, что opkg не сообщил об ошибках. Если ошибка — прекратить,
не применять --force-depends.
```sh
opkg status luci-app-ssclash
sha256sum /opt/clash/config.yaml /opt/clash/bin/clash
ls -l /usr/sbin/ssclash-diagnostics
/opt/clash/bin/clash -d /opt/clash -t
```
Сравнить хэш config.yaml и Mihomo с исходными. Если тест конфигурации
успешен, запустить:
```sh
/etc/init.d/clash start
/etc/init.d/clash status
```
Открыть LuCI, Ctrl+F5 (обновить кэш страницы).

## 6. Функциональное тестирование

Первый тест при выключенном IPv6 на WAN (контроль). В Local Rulesets
добавить безопасный тестовый домен в уже используемый локальный список,
который прописан в rule-providers. Save. Не нажимать Restart Core
или Reload Config дополнительно.

Ожидается сообщение List saved + Local rule-providers updated: N.
Проверить, что новое соединение с тестовым доменом в dashboard
Mihomo соответствует нужному RULE-SET. Старое TCP-соединение может
продолжать работать по прежнему правилу; открыть новое соединение/
новое окно браузера. Сравнить время начала работы после Save.

Повторить тот же тест при включённом WAN IPv6, затем снять:
```sh
/usr/sbin/ssclash-diagnostics > /tmp/ssclash-v01-ipv6.txt
```
И ещё раз при выключенном WAN IPv6:
```sh
/usr/sbin/ssclash-diagnostics > /tmp/ssclash-v01-ipv4.txt
```
Для анализа передать 4 текстовых файла диагностики, версию Mihomo,
режим TPROXY/MIXED/TUN и скрин результата Save. Указать: время,
правило в dashboard, отличается ли поведение IPv4/IPv6.

Ожидаем, что обновление локального списка больше не зависит от
автоматического интервала. Если IPv6 по-прежнему мешает прохождению
соединения, это предмет v0.2/v0.3, а не ошибка самой установки v0.1.

## 7. Откат

После бэкапа и при локальном доступе:
```sh
/etc/init.d/clash stop
opkg --force-downgrade install /tmp/luci-app-ssclash_4.7.1-r1_all.ipk
opkg status luci-app-ssclash
/opt/clash/bin/clash -d /opt/clash -t
```
При успешном тесте — /etc/init.d/clash start. При повреждении
конфигурации не запускайте ядро; восстановите config.yaml/settings/lst
из вашей приватной резервной копии, потом повторите тест.
Не удаляйте пакет и /opt/clash без необходимости.

## 8. Статус проверки
Проверены Node.js-тесты механизма live update (mock RPC/API), тесты
архивов IPK tar/gzip и ar/gzip на синтетическом пакете (не пригоден
для установки), проверка SHA и отказ при неожиданных исходниках,
shell-синтаксис диагностики. Реальная сборка оригинального IPK выполняется
в GitHub Actions. Работа на роутерах ещё не подтверждена.

Upstream: https://github.com/zerolabnet/SSClash/tree/v4.7.1
Лицензия исходных доработок GPL-2.0-only; оригинальные права и LICENSE сохраняются.
