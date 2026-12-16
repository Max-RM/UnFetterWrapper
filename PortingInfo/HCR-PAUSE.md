# HCR — пауза, с чего продолжать

Дата: 2026-12-11. Hill Climb Racing 1.27.0.32, ARM32, хост `x104_profile_hcr`.
Работу по зависанию и педалям остановили по просьбе. Дальше — Minecraft 1.1.5 ARM32.

## Что уже работает

- Монеты: клик по пещере только пишет число в dword `RVA 0x11AFFC`. Начисление делает UI-тик (`x104_hcr_grant_queued_coins` в `x104_app_ui_tick`), после очереди сообщений, на UI-потоке. Вызов `sub_41E240` (`RVA 0x1E240`) только оттуда, и только если виджет жив. Иначе насыщающее сложение в глобал монет `RVA 0x1A6630`. Не вызывать с потока клика `4A2634` (сейв), `40BC30`, `409B9C`.
- Пещера 66 байт: файл `0x11A360`. Вход: файл `0x8F38` → `b.w` в пещеру. Хранилище: файл `0x2B050` `cbz` → `b`.
- Чистый пакет: `tools/make_hcr_package.py`. Имя exe обязательно содержит `HillClimbRacing`, не сокращать до `HCR`. Маркер `.Win32Craft` = ровно `Hill Climb Racing` без перевода строки. Сейвы `%APPDATA%\Win32Craft\HillClimbRacing`. Языковой переключатель Hindi/Ukrainian откатили, не возвращать.
- `vcruntime140.dll` ARM32 лежит в `arm32/bin` и копируется пакетом. Без неё на Win11 ARM64 процесс умирает `0xC000007B` до `win32craft.log` (загрузчик берёт ARM64/x86 CRT). `Hostx64\arm\vcruntime140.dll` — это x64, не класть.
- На POCO (Win11 ARM64) старая папка после подкладки CRT: покупки и выход из уровня работают, Present `S_OK`, HARDWARE `0x9300` (Adreno 640). Чистый пакет выложен в `D:\TMP\HCR_1.27.0.32_ARM32_Win32Craft`, exe `Win32Craft.HillClimbRacing.exe`, задача `\HCRPOCO`, хост от 24 Nov 2026 16:28:01. Зависание на этой чистой копии ещё не перепроверено.

## Что не доделано

Заморозка кадра: выход из уровня, завершение уровня, покупка машины, прокачка деталей. Кадр стоит, музыка играет. Перенос доставки отложенного касания из-под замка `x104_ui_pass` зависание не убрал. Пользователь сказал, что это не баг касания. Теорию тача больше не крутить, пока не попросят.

Педали газа/тормоза стали чуть лучше и тоже на паузе, пока не закрыто зависание. Лунный посадочный модуль требует обе педали сразу.

Не возвращать: опрос `GetPointerInfo` с UI-тика, `WM_POINTERLEAVE`, переиспользование id (это вешало рестарт/паузу/выход). Не вызывать игру из потока клика по монетам.

## Где запускать

- POCO X3 Pro, Win11 ARM64: `192.168.0.6`, компьютер `PHONE-70F0NVPUN`, пользователь `MaxRM`. WinRM 5985 открыт правилом profile=any. `LocalAccountTokenFilterPolicy=1`, `forceguest=0`, rootSDDL включает SID пользователя. Учётку RT `DESKTOP-B20NEQC\user1` для телефона не использовать.
- Запуск GUI только интерактивной задачей (`schtasks /IT`), `DisallowStartIfOnBatteries=false`, `StopIfGoingOnBatteries=false`, рабочий каталог задан. Прямой `exe` из WinRM уходит в session 0 и GUI не поднимает.
- Surface RT (`192.168.0.2`, `DESKTOP-B20NEQC\user1`) — ConstrainedLanguage, копировать base64+certutil. К паузе WinRM на планшете не отвечал.

## Ключ хоста

Профиль `hillclimbracing`: `X104_FEAT_XAML_PAGE | X104_FEAT_SM4_SHADERS | X104_FEAT_KEYBOARD_PAD | X104_FEAT_FL9_LIE`. `size_of_image_patched 0x001C9000`, trampoline `0x0011AF50`, winmain wrapper `0x0011A664`, data `Win32Craft\HillClimbRacing`. Предпочтительная база `0x400000`, на запуске другая; абсолютные `movw/movt` — релок `IMAGE_REL_BASED_ARM_MOV32T` (7). Файл = VA − `0x400C00`.

Лог монет: строка `X104 hcr coins:`. Гейт `x104_profile == &x104_profile_hcr`.
