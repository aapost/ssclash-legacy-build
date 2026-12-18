# SSClash Legacy v0.4 — IPv4+IPv6 TEST
luci-app-ssclash 4.7.1-r5 (all), original SSClash 4.7.1 + проверенная v0.1
+ изолированный IPv6 v0.3. Upstream commit 4ee3075ad2b77b524e27b2444299635cddb30f9b.
Новая автоматическая настройка режима, **IPv6 не активируется при установке**.

## Отличия от v0.3
- ssclash-v6 enable br-lan fakeip: проверяет LAN/режим, консервативно
  редактирует существующий block YAML (global ipv6, dns.ipv6,
  dns.fake-ip-range6, именованный listener ::1:7895). Другие списки,
  правила, DNS-серверы, secret, subscriptions не меняются.
  Кандидат проверяется Mihomo -d /opt/clash -f <candidate> -t
  до изменения оригинала. Сохраняются исходный YAML и SHA256
  изменённого файла; только после проверки записывается opt-in marker.
- mode fakeip|full: переключает scope IPv6 перехвата без изменения YAML.
- restore: возвращает исходный YAML, если он не был дополнительно
  отредактирован после enable. При несовпадении SHA256 отказывается
  перезаписывать изменения пользователя, сохраняет backup.
- fakeip: как v0.3, только IPv6 Fake-IP fd42:5353:636c::/64,
  выбранный LAN bridge. full: дополнительно global IPv6 2000::/3
  TCP/UDP, направляемые через WAN по FIB. Контрольный forward drop
  не даёт подходящему глобальному трафику уйти напрямую через
  выбранные WAN devices, если TPROXY не захватил поток.
  Локальный IPv6, NDP/ICMPv6 не перехватываются.
- IPv4 остаётся на существующих таблицах 100/101, IPv6 на table 166
  и mark 0x66. Новый listener лишь loopback ::1:7895.
- Сохранены upgrade guard postrm, защита от лишнего hotplug refresh,
  быстрое обновление File providers из v0.1, диагностика без timeout.

## Ограничения
Проверено тестами упаковки и mock netlink/shell/API/config; реальная
проверка ядра/совместимости Mihomo 1.19.35 на устройстве ещё предстоит.
В full mode FIB сопоставляет destination и incoming interface с WAN
default devices. Source-specific IPv6 route, PBR, другие марки и
неподдержанный fib/tproxy могут препятствовать перехвату; тогда трафик
может быть заблокирован, а не незаметно перенаправлен. nft -c проверяется
на устройстве до добавления таблицы. Включать full лишь после fakeip.
При изменении WAN6 device требуется restart SSClash. Для IPv6 вне
2000::/3, других LAN, router-originated, протоколов кроме TCP/UDP полного
перехвата нет; это не гарантия отсутствия утечек IPv6. Для real IPv6
domain routing зависит от DNS/sniffer и правил; IP-only поток может
не иметь имени домена. Не гарантируется доступность конкретного сайта
или поддержка IPv6 на стороне прокси. НЕ меняется глобальная WAN IPv6
конфигурация, RA/DHCPv6, DNS upstream или fw4 default. Требуется
INTERFACE_MODE=explicit, PROXY_MODE=mixed|tproxy, nftables, tproxy-port:7894
и routing-mark:2, enabled DNS fake-ip. TUN auto-route/auto-redirect
должны быть false. Не используйте диапазон Fake-IP, пересекающийся с LAN.
IPv6 TPROXY и fib kernel modules должны поддерживаться прошивкой.
Строгий YAML edit поддерживает распространённые block mapping/list,
не универсальный YAML. При сложных ключах / flow DNS/listeners / custom
fake-ip-range6 / конфликте listener он отказывается, оригинал не меняется.
Не добавляйте отдельные дубликаты yaml keys вручную.
Для manual v0.3 opt-in marker можно использовать mode, но restore
работает только при автоматическом backup v0.4.
Не открывать controller на WAN, не тестировать через SSH, проходящий
через тестируемый туннель. При остановке SSClash часть трафика может
идти напрямую. Все резервные файлы YAML/провайдеров приватны.

## 1. GitHub Actions
Распаковать в C:/ssclash-legacy-build поверх существующего проекта,
включая .github, сохранить .git. При наличии предыдущих тестов
check_v03_ipk.py/install-v03.sh их можно удалить из репозитория
(не выполнять с нового пакета); новый workflow использует v04.
```bash
cd /c/ssclash-legacy-build
git add .
git commit -m "SSClash Legacy v0.4 automated IPv6 setup"
git push origin main
```
Actions → SSClash Legacy v0.4 → Artifacts → SSClash-Legacy-v0.4-IPK.
Сборка ~1–3 минуты, kernel не собирается. Проверить sha256sum -c SHA256SUMS.
CI скачивает фиксированный upstream r1 IPK; локальный архив использует
точный проверенный r2 IPK, одинаковые изменения. Не игнорировать ошибки.

## 2. Установка
Начать с WH3000 Pro и локального LAN/SSH, сохранить прежний IPK r4 или r2,
backup рабочих конфигов/списков на ПК. Восстановить Zashboard если он
недоступен: скрипт может сохранить имеющиеся UI файлы, не вернуть удалённые.
Проверить место и RAM, при временном копировании /tmp/clash потребуется
дополнительное место:
```sh
df -h /tmp /overlay
du -sh /opt/clash/ui /opt/clash/lst /tmp/clash 2>/dev/null
free
```
Загрузить IPK и install-v04.sh в /tmp, после проверки SHA256.
```sh
sh /tmp/install-v04.sh /tmp/luci-app-ssclash_4.7.1-r5_all.ipk
```
Скрипт сохраняет существующие данные, устанавливает и оставляет службу
остановленной. Запомнить PRIVATE backup и перенести на ПК; не публиковать.
Если ошибка — не начинать настройку и не удалять backup.
```sh
opkg status luci-app-ssclash
/usr/sbin/ssclash-v6 status
/opt/clash/bin/clash -d /opt/clash -t
```
При configured:no это ожидаемо до enable. Если прежний opt-in уже был
активен, он сохраняется (marker v03 совместим), не включать заново.
Убедиться, что есть IPv4 и IPv6 default route на WAN, LAN bridge корректен.
Не менять настройки WAN из SSH, если потеряете доступ.

## 3. Автоматически настроить IPv6 (первый тест)
При остановленном SSClash включить IPv6 на WAN штатными настройками
роутера; убедиться, что WAN получил IPv6 default route, LAN клиент
получил собственный пригодный для отправки IPv6 адрес.
```sh
ip -6 route show default
ip -6 addr show dev br-lan
/usr/sbin/ssclash-v6 enable br-lan fakeip
```
Если LAN bridge у вас другой, заменить br-lan. Команда НЕ запускает
Mihomo; она готовит YAML, проверяет и сохраняет backup.
Успех: "IPv6 config validated and prepared (fakeip)".
Если сообщает отказ — прислать причину (без приватных данных).
После успеха:
```sh
/etc/init.d/clash start
/etc/init.d/clash status
/usr/sbin/ssclash-v6 status
```
Ожидаем:
- configured: br-lan, mode: fakeip
- global ipv6: true, dns ipv6: true
- table ip6 ssclash_v6, rule pref 1066 fwmark 0x66 lookup 166,
  local default dev lo table 166
- tcp6/udp6 port 7895 sockets >=1.
Если нет таблицы/слушателя, не переходить к full, проверить logread
и вернуть исходный конфиг через restore.

## 4. Тесты IPv4+IPv6
На роутере:
```sh
nslookup -type=A chatgpt.com 127.0.0.1
nslookup -type=AAAA chatgpt.com 127.0.0.1
/usr/sbin/ssclash-v6 status
```
Для домена из своего активного fake-ip-filter whitelist ожидается
IPv4 198.18.x.y и IPv6 fd42:5353:636c:... . Если A/AAAA real IP или
нет ответа, это не Fake-IP проверка соответствующего семейства.
Не добавлять произвольные правила автоматически.
На компьютере в LAN очистить DNS (Windows ipconfig /flushdns),
закрыть браузер и запустить:
```cmd
curl.exe -4 -I --noproxy "*" --connect-timeout 5 --max-time 15 https://chatgpt.com/
curl.exe -6 -I --noproxy "*" --connect-timeout 5 --max-time 15 https://chatgpt.com/
```
С HTTP 403/301/200 возможен ответ удалённого сервиса; для проверки
прокси важны Zashboard rule/chain и IPv6 counters до/после.
Запрос с роутера не доказывает IPv6 TPROXY LAN. Если Zashboard
не видит подключение или отсутствует IPv6 fake mapping — сообщить,
не делать новые правки. Добавить свежий домен в используемый локальный
список, Save, повторить A/AAAA, curl -4/-6 и Zashboard.
Снять диагностику:
```sh
/usr/sbin/ssclash-diagnostics chatgpt.com
logread -e ssclash-v6 | tail -n 40
```
Скрипт status выводит интерфейсы/марки/счётчики, не secret.

## 5. Расширенный IPv6 режим
Только если fakeip проверен. Не включать full для критичной сети без
локального доступа и возможности отката. Этот режим делает дополнительный
TPROXY global IPv6 TCP/UDP к WAN, причём трафик, не захваченный
перехватом, может блокироваться forward guard при подходящих условиях.
```sh
/etc/init.d/clash stop
/usr/sbin/ssclash-v6 mode full
/etc/init.d/clash start
/usr/sbin/ssclash-v6 status
```
Ожидаем дополнительные rules с ip6 daddr 2000::/3,
fib daddr . iif oifname { "<твой WAN dev>" }, отдельные counters.
Сравнить запросы к Fake-IP и к домену с реальным AAAA,
проверить цепочку прокси в Zashboard. Full не заставляет rule DIRECT
работать через прокси и не гарантирует, что имя извлечено из IP.
Если site перестал работать/счётчик forward_guard растёт — вернуть:
```sh
/etc/init.d/clash stop
/usr/sbin/ssclash-v6 mode fakeip
/etc/init.d/clash start
```

## 6. Откат режима IPv6
При остановленной службе:
```sh
/etc/init.d/clash stop
/usr/sbin/ssclash-v6 restore
/usr/sbin/ssclash-v6 status
/opt/clash/bin/clash -d /opt/clash -t
```
Restore вернёт исходный YAML и удалит marker, только если SHA совпадает.
Если файл был изменён после enable, он откажется — оригинал остаётся в
/opt/clash/.legacy-v04-original.yaml. Не удалять backup и не перезаписывать
конфигурацию, пока не сравните (там секреты). Для manual v03 marker
restore невозможен: восстановить свой прежний YAML и ssclash-v6 disable.
Если config test успешен, стартовать службу, очистить DNS-кэш LAN клиента.
При необходимости отключить WAN IPv6 штатным способом.
Для полного отката IPK сначала restore/disable и убедиться, что
table ip6 ssclash_v6 отсутствует, остановить службу и установить прежний
верифицированный IPK через opkg --force-downgrade install <старый IPK>.
Не применять --force-depends, не очищать глобальные таблицы nft.
