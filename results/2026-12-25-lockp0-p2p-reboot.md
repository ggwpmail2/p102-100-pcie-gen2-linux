# P102-100: `--lock-p0` поверх P2P (ребут 2026-12-25)

Цель: убрать залипание GDDR5X на 405 МГц (bzbk `--lock-p0`), не сломав P2P
(`results/2026-12-25-p2p-enable.md`). Host `192.168.1.131`, драйвер 580.196.07.

## Что изменено

`/etc/modprobe.d/99-p102-gen2.conf` (бэкап
`/root/p102-p2p-test/99-p102-gen2.conf.pre-lockp0`):

```
options nvidia NVreg_RegistryDwords="RmForceEnableGen2=1;RMPcieLinkSpeed=1;ForceP2P=0x111;CLForceP2P=0x111;RMDisableFeatureDisablement=1;OverrideMaxPerf=0x1;PowerMizerEnable=0x1;PerfLevelSrc=0x2222;PowerMizerDefault=0x1;PowerMizerDefaultAC=0x1"
options nvidia NVreg_DmaRemapPeerMmio=0 NVreg_DynamicPowerManagement=0x00
```

P2P-ключи и запрет `RMPcieP2PType/RMForceStaticBar1/PeerMappingOverride/RMForceP2PType`
сохранены дословно. `scripts/install.sh` обновлён: пишет этот же набор
(плюс P2P) и принимает `--lock-p0`.

Попутно: `p102-power-limit.service` не стартовал после ребута из-за
`Requires=nvidia-persistenced.service` (p102gen2 временно останавливает
persistenced). Заменено на `Wants=nvidia-persistenced.service` (бэкап
`/root/p102-p2p-test/p102-power-limit.service.pre-lockp0`), вручную запущен,
лимит снова 200 Вт на обеих картах. Следующий ребут должен проверить автозапуск.

## Проверка после ребута (02:47)

- `/proc/driver/nvidia/params`: `DynamicPowerManagement: 0`, `DmaRemapPeerMmio: 0`,
  `RegistryDwords` содержит и P2P, и PowerMizer-ключи.
- Ссылки: обе `5.0 GT/s PCIe`, width `4`; `pcie.link.gen.current=2`.
- P2P: `nvidia-smi topo -p2p r/w` = `OK` в обе стороны.
- `/root/p2p_check.cu` (CT100, sm_61, 64 МиБ): `canAccessPeer 1/1`,
  remote kernel READ/WRITE + `cudaMemcpyPeer` PASS в обе стороны,
  `P2P_BIDIRECTIONAL_DATA_INTEGRITY_PASS`.
- Мониторинг NVML: постоянных `mon.sh`/`p102-temp-guard.sh` нет; p3 не требуется.

## Цена `--lock-p0` на P102 (замерено)

В простое (0% compute apps): `P0`, SM ~1860–1898 МГц, mem 5508 МГц,
**66–83 Вт на карту (~150 Вт на две)**. Это выше, чем 22–41 Вт у P104 в bzbk.
Откат: вернуть строки из бэкапа (только Gen2+P2P) и перезагрузиться.
