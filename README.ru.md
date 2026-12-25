# P102-100 в Linux: PCIe Gen2 и P2P

[English](README.md) · [Результаты тестов](BENCHMARKS.ru.md) · [Как это работает](docs/how-it-works.ru.md) · [Для ИИ-агентов](AGENTS.md)

NVIDIA P102-100 — дешёвая майнинговая карта с 10 ГБ памяти. С завода её шина PCIe зажата на скорости Gen1, а две карты не могут обмениваться данными напрямую. Этот проект снимает оба ограничения в Linux, и карта становится полезнее для локальных LLM.

| | С завода | С этим проектом |
|---|---|---|
| Шина PCIe | Gen1 x4, 2.5 GT/s | **Gen2 x4, 5.0 GT/s** |
| Копирование в карту | 0,78 ГБ/с | **1,62 ГБ/с** |
| Копирование из карты | 0,85 ГБ/с | **1,67 ГБ/с** |
| Прямой доступ карта — карта (P2P) | нет | **есть, 1,43 ГБ/с в каждую сторону** |

В BIOS карты и её фьюзы ничего не записывается. Настройки шины пропадают при выключении, а служба применяет их заново при каждой загрузке.

## Что это даёт на практике

- **Gen2** полезнее всего, когда модель не влезает в видеопамять и часть её лежит в оперативной. На одной карте Qwen4-35B-A3B читает запрос на 29–75% быстрее. Генерация быстрее на 32–58% в ninfer и на 5–7% в llama.cpp.
- **P2P** помогает, когда две карты вместе считают каждый слой. В vLLM с tensor parallel чтение запроса быстрее на 11–12%. При делении модели по слоям разницы нет.

Скорость на двух картах по моделям и движкам:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/engines-dark.svg">
  <img alt="Диаграмма: скорость prefill и decode разных движков на двух P102-100" src="docs/img/engines-light.svg" width="860">
</picture>

Prefill — как быстро модель читает запрос, decode — как быстро пишет ответ. Все модели, движки и настройки собраны в **[BENCHMARKS.ru.md](BENCHMARKS.ru.md)**.

## Перед установкой

Понадобится:

- одна или несколько P102-100 (PCI ID `10de:1b07`, до 8 штук);
- рабочий проприетарный драйвер NVIDIA (`nvidia-smi` видит карты);
- заголовки текущего ядра, `gcc`, `make` и `python3` (и `zstd`, если модули ядра с расширением `.ko.zst`);
- права root и возможность выключить и включить компьютер.

Проверено только на одной машине: Huananzhi X99-BD4 v1.2, Proxmox VE 9.2.2, ядро `7.0.14-25-pve`, драйвер 580.196.07 с патчем [NVIDIA-patcher](https://github.com/dartraiden/NVIDIA-patcher). С другими драйверами и платами результат может отличаться.

> [!WARNING]
> Проект патчит модуль ядра NVIDIA и меняет недокументированные регистры карты. При неудаче карта может пропасть с шины до полной перезагрузки. Не ставьте это на машину, к которой нет физического доступа. Всё на ваш риск.

## Установка

```bash
git clone https://github.com/ggwpmail2/p102-100-pcie-gen2-linux
cd p102-100-pcie-gen2-linux
sudo python3 scripts/patch_nvidia_ko.py check   # должно быть UNPATCHED или PATCHED
sudo bash scripts/install.sh
sudo reboot
```

Если `check` пишет `UNKNOWN`, ваша версия драйвера не поддерживается, дальше не продолжайте. Установщик в этом случае тоже остановится сам и ничего не изменит.

По желанию: `install.sh --lock-p0` постоянно держит частоту памяти на максимуме. Это лечит карты, которые застревают на 405 МГц и выдают около 3 токенов в секунду. Цена — 51–83 Вт на карту в простое.

## Проверка

```bash
for b in $(lspci -Dn | awk '/10de:1b07/ {print $1}'); do
  echo "$b $(cat /sys/bus/pci/devices/$b/current_link_speed) x$(cat /sys/bus/pci/devices/$b/current_link_width)"
done
nvidia-smi topo -p2p r
```

У каждой карты должно быть `5.0 GT/s PCIe x4`. Если карт две, в таблице P2P между ними должно стоять `OK`.

`OK` в этой таблице ещё не значит, что данные доходят без ошибок. Чтобы проверить сами данные, соберите тест в CUDA toolkit, который ещё поддерживает Pascal (у нас 12.9):

```bash
nvcc -gencode arch=compute_61,code=sm_61 -o p2p_check tests/p2p_check.cu && ./p2p_check
```

В конце должно быть `P2P_BIDIRECTIONAL_DATA_INTEGRITY_PASS`.

## Если что-то не так

| Симптом | Что делать |
|---|---|
| После перезагрузки всё ещё 2.5 GT/s | Посмотрите `systemctl status p102gen2` и `dmesg \| grep p102gen2kr`. Проверьте, что слот поддерживает 5 GT/s. |
| Перестало работать после обновления ядра или драйвера | Запустите `install.sh` ещё раз и перезагрузитесь: патч и модуль привязаны к конкретному ядру и драйверу. |
| Карта пропала с шины, Xid 79 | Полная перезагрузка. Если повторяется, добавьте `pci=noaer` в параметры ядра. |
| Служба зависла на unbind | Карту кто-то держит. Закройте `nvtop`, `btop` и программы на CUDA, затем перезагрузитесь. |
| Около 3 токенов в секунду | Память застряла на 405 МГц. Проверьте `nvidia-smi --query-gpu=clocks.mem --format=csv` и включите `--lock-p0`. |
| Лимит мощности вернулся на 250 Вт | Его сбрасывает перезапуск `p102gen2`. Задайте свой `nvidia-smi -pl` заново. |

Удалить всё:

```bash
sudo bash scripts/uninstall.sh
sudo reboot
```

## Что лежит в репозитории

| Путь | Содержимое |
|---|---|
| [`scripts/`](scripts) | установка, удаление, патч `nvidia.ko` |
| [`src/`](src), [`systemd/`](systemd) | модуль ядра и служба для загрузки |
| [`tests/`](tests) | проверка целостности данных через P2P |
| [`bench/`](bench) | скрипты замеров и запуска серверов |
| [`results/`](results) | подробные отчёты и сырые замеры |
| [`docs/how-it-works.ru.md`](docs/how-it-works.ru.md) | что делает каждая хитрость и почему не вышел Gen3 |
| [`AGENTS.md`](AGENTS.md) | инструкция для ИИ-агентов (на английском) |

## Благодарности

- [KODAMA-TECHNOLOGY/P102-PCIE2.0ULOCKER](https://github.com/KODAMA-TECHNOLOGY/P102-PCIE2.0ULOCKER): набор регистров для P102-100, версия для Windows
- [bzbk/p104-100-linux-gen2-x16](https://github.com/bzbk/p104-100-linux-gen2-x16): патч `nvidia.ko` в 2 байта, структура модуля, `--lock-p0`
- [WJNKAC/nvidia-p104-unlock-gen2-for-linux](https://github.com/WJNKAC/nvidia-p104-unlock-gen2-for-linux): перехват `nv_pci_probe`, защитный цикл, заметки о безопасности
- [dartraiden/NVIDIA-patcher](https://github.com/dartraiden/NVIDIA-patcher): патч драйвера для майнинговых карт
- [skbskhud/p104-unlock-v3](https://github.com/skbskhud/p104-unlock-v3) и [Cyridd/cmpunlocker](https://github.com/Cyridd/cmpunlocker): исследования Gen3

Лицензия: [GPL-2.0](LICENSE).
