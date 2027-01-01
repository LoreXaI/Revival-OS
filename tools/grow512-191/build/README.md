# Confezionare GROW512 sul TS-419P+

La [patch ordinaria](../../../kernel/grow512-191/README.md) si applica al kernel H3 della 1.91 RC2. Questa procedura produce due coppie di file in un deposito privato. Agisce solo sulle copie di lavoro nel PC. Il dispositivo e le chiavi restano fuori dal processo.

## Riproduzione

Dalla radice pulita della candidata, preparare le [dipendenze H3](../../../kernel/candidate-191/README.md) con toolchain ARM Bootlin GCC 13.3.0, binutils 2.41, e2fsprogs 1.47.2 e prefisso assoluto `CROSS_COMPILE`. `LINUX` è il tar.xz di Linux 6.12.119. `LAB` indica il deposito privato e `OUT` una directory privata nuova. Usare percorsi assoluti. La prima ricetta vincola gli ingressi della serie comune 0001–0011, i cinque delta Ethernet del commit 9f4f372, ext4 e NAPI H3. Parte due volte dal tarball senza riusare i prodotti della prima compilazione.

```bash
set -eu
umask 077
K=tools/grow512-191/build
CONFIG="$LAB/eth-06/a/napi96/a/obj/.config"
for build in first second; do
    nice -n 19 bash "$K/build.sh" "$LINUX" "$CONFIG" "$OUT/$build"
done
nice -n 19 python3 -B "$K/package.py" "$PWD" "$LAB" "$OUT/first" "$OUT/second" "$OUT/kit"
for direction in forward return; do
    (cd "$OUT/kit/$direction" && sha256sum -c SHA256SUMS)
done
```

Il confezionamento riusa la verifica H3 in `kernel/hr-softirq-01/package.py`. Servono il riferimento H3 completo `hr-softirq-01/a/base`, `eth-06/a/napi96/{kit/pair-forward,dtb-a/H3-01B.dtb}` e `smart-final-01/a/rc2/release/{candidate.ext4,p1.json}` nel deposito. Le verifiche coprono i due kernel, note ELF, inventario dei 50 moduli, catalogo effettivo della p1, percorsi del soccorso in RootFS1, indirizzi di decompressione, CRC e spazio nella NOR. Il confronto degli oggetti esclude gli strumenti del PC, gli oggetti aggregati e il carico compresso generato. Nell'oggetto ARM `page_cache_async_ra` deve raggiungere `grow512` e la richiesta da 128 pagine con coda di 32. L'effetto sulle letture richiede un riscontro separato.

## Cosa contiene la consegna?

`kit/manifest.json` identifica andata `forward` e rientro `return` insieme alla p1 RC2 invariata in entrambi i versi. L'etichetta della uImage di andata è `Revival 1.91 H3 GROW512`. Il rientro ricostruisce la uImage H3 originale e la confronta al byte con il riferimento. Le due coppie mantengono SATA-01B e la stessa RootFS1.

Il manifesto registra separatamente il riempimento di consegna FF e quello 00 del writer QTS. Per ogni transizione la procedura di recupero QNAP sostituisce RootFS1. Il writer ripristina gli stessi 9 MiB in 36 blocchi da 256 KiB e scrive i sette blocchi del prefisso del kernel. Identità finale e assenza di scritture sono proprietà diverse. La verifica del manifesto locale e dei CRC non equivale a una firma per dispositivo. L'autorizzazione, la verifica della provenienza e la doppia rilettura della NOR riguardano il percorso presidiato del responsabile del banco. Nessun aggiornamento USB.
