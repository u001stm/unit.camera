# UNIT.CAMERA — P0 alternatives benchmark · 2027-01-01 16:22 MSK

Official owner base: [P0 implementation](https://github.com/u001stm/unit.camera/blob/7be3aff4d6d3e2ee0cd84fcd19b9bd8d1f6fbbb4/PRO-HANDOFF-SCHOOL-TABLET-P0-20270101.md). This is a practical comparator, not a second product, research overview or deployment.

Owner addendum, verbatim:
> Дополнение для Pro: проработай самые интересные гипотезы, а не только стандартный Wi-Fi Sony. Сравни прямой USB-OTG, Remote API с postview, извлечение JPEG из RAW, поток через локальный мост, отдельный канал превью и фоновый GPU-конвейер. Исследуй решения спортивной и студийной съёмки, киноиндустрии и медицинской визуализации. Для каждого варианта нужны реальные замеры скорости, качества и стабильности. Выбери победителя по результатам тестов, а не по описанию технологии.

Three ongoing independent work packages, no conflicting branch writes:
- Main implementation: feature/school-tablet-p0-pro, actual local end-to-end adapter/galley/simulator/security/recovery. Physical Sony/Android USB/Wi-Fi HOLD until real devices.
- Embedded preview + CPU/GPU: research/p0-preview-embedded-gpu-20270101: permitted public RAW/exact embedded source, decode/transform/I/O and quality tradeoffs; GPU actual availability only.
- Bridge + separate priority preview lane: research/p0-preview-stream-20270101: matched local loopback queue + bounded concurrency, fault/recovery, exact content and session gates; cross-industry concrete mechanisms.

## Comparability contract
Direct hardware latency and stability require the actual camera/tablet/connection; local API mock and loopback measure software overhead only. No estimates presented as real hardware throughput. Distinguish physical shutter, remote shutter, standalone postview dimensions/quality and RAW embedded preview; full rendered master never replaced with preview. Output match includes aspect/orientation/ICC/provenance/capture-to-session binding, source byte integrity, exact/appropriate quality metric, unchanged source, and no cross-child leakage. Report actual input count, distinct source SHA, repeat count, timing boundary, p50/p95, final-to-all, bytes, memory and resource conditions. No architecture “winner” where comparable quality/stability not measured. If concurrent load or different corpora prevent a direct speed ranking, present scoped candidates and exact physical decision experiment. No camera firmware, client/child photos, unapproved provider calls, production or main changes.

Status: IN_PROGRESS; no experiment results or hardware claims yet. Exact commits and quantitative outcomes will be appended after verified remote readback.
