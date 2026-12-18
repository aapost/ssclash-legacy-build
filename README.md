# SSClash Legacy v0.3 — TEST, opt-in IPv6 Fake-IP
Пакет: luci-app-ssclash 4.7.1-r4, all. База: v4.7.1-r1 + проверенная
v0.1, НЕ v0.2. Upstream commit 4ee3075ad2b77b524e27b2444299635cddb30f9b.

## Что изменено
- Сохранён алгоритм обновления локальных File providers из v0.1.
  Автоматический DNS flush из экспериментальной v0.2 не переносится.
- IPv4 interception остаётся в inet clash (таблицы 100/101); в трёх
  цепочках добавлены ранние IPv6 return для разделения семейств.
- Опциональный IPv6 Fake-IP interception: собственная nft table ip6 ssclash_v6,
  policy table 166, pref 1066, fwmark 0x66/0xffffffff. Для выбранного
  LAN bridge только TCP/UDP к fd42:5353:636c::/64 через локальный
  именованный Mihomo TPROXY listener ::1:7895.
  В MIXED IPv4 TCP/UDP работают как раньше; IPv6 оба протокола через TPROXY.
  Не изменяются IPv6 default route, RA, DHCPv6, WAN, остальной fw4.
  Перед включением проверяется конфиг, WAN-устройство, конфликт
  таблицы/марки/приоритета, nft -c. При ошибке откат созданных ресурсов
  и отказ запуска SSClash. Для синтетического диапазона есть forward drop
  на выбранном LAN, если TPROXY не захватил пакет.
- Не запускаются повторные HTTP refresh при WAN6/LAN событиях, если
  IPv4 default route не поменялся. Идентичный IPv4 reconnect может
  отложить refresh до cron. Не удаляется чужой lock по таймауту;
  нет автоматического restart из update. В остальном upstream update
  и обработчики сохраняются. Не устранены все ограничения парсеров.
- postrm не удаляет UI, runtime files, config backup в режиме upgrade.
  При первом переходе со старого r2/r3 выполняется старый postrm,
  поэтому есть отдельный install-v03.sh, сохраняющий config/settings,
  локальные списки, UI и провайдеры в частном каталоге вне /tmp/clash.
  Он не может восстановить уже удалённые ранее файлы.

## Ограничения / безопасность
Это первый тест настоящего IPv6 Fake-IP interception, НЕ полностью
универсальная IPv6 поддержка. Только явно указанный LAN bridge,
INTERFACE_MODE=explicit, PROXY_MODE=mixed или tproxy на nftables.
IPv6 real-IP, IP-CIDR6 и трафик самого роутера не перехватываются.
Нативный IPv6 может идти напрямую; не считать v0.3 защитой от утечек.
IPv6-прокси/провайдер и доступность IPv6 назначения — независимые условия.
Не включать авто-маршрутизацию TUN (auto-route/auto-redirect false).
Не использовать такой диапазон Fake-IP, если он пересекается с LAN/ULA.
В helper фиксированы диапазон, port, mark, table и pref; конфликт проверяется
по таблицам/priority/точному mark, но сложные masked rules PBR ещё не покрыты.
Включение только по явной команде; запуск без маркера не добавляет v6 table.
Если служба остановлена, а клиенты сохранили синтетические адреса,
очистить клиентский DNS (особенно после отката).
Проверки на Linux mock/shell и перепаковке прошли. Реальной nft kernel
проверки/запуска на роутере пока нет. Установка тестовая, с локальным LAN SSH.
Не используйте удалённое подключение через тестируемый туннель.

## 1. GitHub Actions
Распаковать в C:/ssclash-legacy-build поверх существующего проекта,
включая .github, не заменяя .git.
```bash
cd /c/ssclash-legacy-build
git add .
git commit -m "SSClash Legacy v0.3 opt-in IPv6 Fake-IP"
git push origin main
```
Actions → SSClash Legacy v0.3 → Artifacts → SSClash-Legacy-v0.3-IPK.
Сборка ~1–3 мин, ядро не пересобирается.
Проверить sha256sum -c SHA256SUMS в распакованном архиве на ПК.
CI использует точный SHA256 upstream original IPK.
Локальный готовый IPK собран из проверенного r2 с фиксированным SHA256.
Обе сборки используют те же патчи.

## 2. Сначала восстановить рабочую базу IPv4
Если после v0.2/отката Zashboard/сайты не работают, сначала восстановить
свои заведомо рабочие config.yaml, settings, lst, UI (если был backup)
и убедиться, что v0.1 работает. Новый пакет не восстанавливает
уже удалённые данные. API и Zashboard проверить:
```sh
curl -4 --noproxy '*' -sS --connect-timeout 3 --max-time 8 -o /dev/null -w 'API: %{http_code}\n' http://127.0.0.1:9090/version
curl -4 --noproxy '*' -sS --connect-timeout 3 --max-time 8 -o /dev/null -w 'UI: %{http_code}\n' http://127.0.0.1:9090/ui/
ls -ld /opt/clash/ui
```
200/401 API означает сервер отвечает. UI 404 может означать отсутствующие
файлы. Если другой port/TLS, адаптировать тест. Не открывать API на WAN.

## 3. Установка
Сохранить старый r2 IPK и личную резервную копию (на ПК, приватно).
Проверить свободную RAM и /tmp/overlay. В режиме tmpfs копирование
cache/provider files временно удваивает занятую ими память.
```sh
df -h /tmp /overlay
du -sh /opt/clash/ui /opt/clash/lst /tmp/clash 2>/dev/null
free
```
Загрузить IPK и install-v03.sh в /tmp. Использовать именно установщик,
чтобы защитить данные от postrm предыдущего пакета:
```sh
sh /tmp/install-v03.sh /tmp/luci-app-ssclash_4.7.1-r4_all.ipk
```
Установщик останавливает сервис, копирует файлы, устанавливает IPK,
возвращает копии, оставляет сервис остановленным. Запомнить путь
PRIVATE backup; перенести на ПК до перезагрузки. Если ошибка — не
запускать сервис и не удалять backup. В backup есть секреты и подписки.
Файл DHCP сохранён только для аварийного ручного восстановления, UCI
автоматически не переписывается.
Сверить версию, убедиться в отсутствии opt-in и проверить YAML:
```sh
opkg status luci-app-ssclash
/usr/sbin/ssclash-v6 status
/opt/clash/bin/clash -d /opt/clash -t
```
При успешном тесте:
```sh
/etc/init.d/clash start
/etc/init.d/clash status
```
Ctrl+F5 LuCI; проверить исходный IPv4 Save, UI и доступ в интернет.
IPv6 Mihomo пока false, WAN IPv4. Не переходить дальше, если baseline
нестабилен. Затем включить WAN IPv6, оставив оба ipv6:false, проверить
отсутствие регрессии. Если Zashboard недоступен — проверить API из LAN
по IPv4 и loopback (не менять secret или открывать API в WAN).

## 4. Активировать IPv6 Fake-IP
Сохранить отдельную копию заведомо рабочего config.yaml:
```sh
umask 077
cp -p /opt/clash/config.yaml /opt/clash/config.yaml.v03-ipv4-backup
/usr/sbin/ssclash-v6 configure br-lan
```
br-lan — только после проверки, что это настоящий LAN bridge, не WAN.
В существующем config.yaml изменить **только** указанные параметры,
не заменять остальные секции или добавлять дубликаты top-level keys.
Сохраняются существующие proxies, rules, providers, secret, DNS и т.д.
```yaml
ipv6: true
tproxy-port: 7894
routing-mark: 2

dns:
  enable: true
  enhanced-mode: fake-ip
  ipv6: true
  fake-ip-range6: "fd42:5353:636c::1/64"
  # Остальные настройки dns без изменений.

listeners:
  - name: ssclash-ipv6
    type: tproxy
    listen: "::1"
    port: 7895
    udp: true
  # Если listeners уже есть, добавить элемент в существующий список.
```
В MIXED оставить tun.auto-route:false, tun.auto-redirect:false,
device:clash-tun, текущий stack (system). Не включать из UI
другой proxy mode во время теста. Проверить конфигурацию:
```sh
/opt/clash/bin/clash -d /opt/clash -t
```
Только если успех, полностью перезапустить SSClash, НЕ Reload:
```sh
/etc/init.d/clash restart
/etc/init.d/clash status
/usr/sbin/ssclash-v6 status
```
Ожидаются table ip6 ssclash_v6, rule pref 1066 fwmark 0x66 lookup 166,
local default dev lo table 166, IPv6 TCP и UDP socket 7895.
При отсутствии любого из них остановить эксперимент и вернуть IPv4
конфигурацию, не добавлять правила вручную. Никаких изменений fw4 WAN.

## 5. Тест с LAN клиента
Проверить, что IPv6 работает на клиенте (не только на WAN роутера),
есть IPv6-адрес для исходящих соединений; RA/PD зависит от провайдера.
На Windows ipconfig /flushdns; полностью закрыть браузер.
Добавить свежий домен в выбранный активный локальный доменный RULE-SET
с соответствующим Fake-IP whitelist, Save (без restart). 
```sh
nslookup -type=A ntc.party 127.0.0.1
nslookup -type=AAAA ntc.party 127.0.0.1
/usr/sbin/ssclash-v6 status
```
Используйте собственный новый тестовый домен из нужного правила.
Для выбранного Fake-IP ожидаются IPv4 198.18.x.y и IPv6 fd42:5353:636c:...
Если AAAA real-IP или пустой, это не тест IPv6 Fake-IP.
С Windows LAN-клиента (не с роутера):
```cmd
curl.exe -4 -I --connect-timeout 5 --max-time 15 https://ntc.party/
curl.exe -6 -I --connect-timeout 5 --max-time 15 https://ntc.party/
```
После каждого запроса проверить counters в ssclash-v6 status и
совпадение RULE-SET в Zashboard. HTTP 200 сам по себе не доказывает
проксирование. Для IPv6 ожидается рост TCP TPROXY counter при запросе
к синтетическому AAAA. UDP проверять отдельным приложением/QUIC.
Router-originated IPv6 fake-IP curl не является тестом этой версии:
перехватывается только LAN. Для диагностики:
```sh
/usr/sbin/ssclash-diagnostics ntc.party
logread -e ssclash-v6 | tail -n 40
logread -e clash-hotplug | tail -n 30
```
Не отправлять секреты/приватные URL. Затем проверить повторное добавление
свежего домена и только после успеха попробовать WAN reconnect.
До следующего этапа не отключать WAN IPv6 при включённом opt-in.
Если нативный IPv6 уходит DIRECT, это ожидаемо вне fake-range, не
использовать как доказательство работы прокси.

## 6. Выключение эксперимента / откат
Сначала вернуть исходную IPv4 конфигурацию (из сохранённой копии).
В локальном SSH:
```sh
/etc/init.d/clash stop
/usr/sbin/ssclash-v6 disable
cp -p /opt/clash/config.yaml.v03-ipv4-backup /opt/clash/config.yaml
/opt/clash/bin/clash -d /opt/clash -t
```
Проверить отсутствие table ip6 ssclash_v6 и rule 1066;
только после успешного config test включить SSClash, очистить DNS клиента.
WAN IPv6 выключить, если нужно вернуться к прежнему режиму.
Если требуется полный откат пакета, остановить службу, убедиться что
отключён v6 helper, затем opkg --force-downgrade install <старый проверенный r2 IPK>.
Не использовать --force-depends, не очищать глобальные nft tables/routes.
Не удалять /opt/clash целиком. В случае сбоя восстановить выбранные файлы
из частного backup, не стирая рабочие данные. Сравнить хэш YAML и settings.
