# Verifica offline del ciclo degli interrupt

ETH-05A ed ETH-05B sono [patch alternative](../../../../../../kernel/patches/6.12/ethernet/alternatives). Ciascuna si applica al sorgente ETH-04 con SHA-256 `d391ccb420f7e27b53874ed91e4951d312216155b773d06bf31e844034a88b9c`. Preparare due alberi distinti con lo [script Ethernet](../../../../../../kernel/scripts/prepare-mv643xx-lab.sh) in modalità `eth04` e applicare una patch per albero con `patch -p1 --fuzz=0`.

Eseguire con Python 3 e un compilatore C host con ASan e UBSan. Passare la cartella `artifacts` del banco Ethernet e i due sorgenti risultanti.

```sh
python3 -B check.py "$LAB_ARTIFACTS" \
  --a "$TREE_A/drivers/net/ethernet/marvell/mv643xx_eth.c" \
  --b "$TREE_B/drivers/net/ethernet/marvell/mv643xx_eth.c" --controls
```

Il banco compila il codice effettivo di apertura, IRQ, poll, completamento NAPI, timer e arresto usando simulazioni deterministiche di ring, stack e registri. Varia sia il livello della linea sia il modo in cui si forma il sommario delle cause estese. Verifica TX, RX, link, cause concorrenti, riarmo, budget zero e riapertura. I controlli negativi nascondono una causa mascherata o perdono una causa arrivata dopo la lettura. Il runner deve rilevare entrambi.

I risultati riguardano il software in questi modelli. La propagazione fisica delle cause, la latenza effettiva delle scritture, DMA e costo CPU richiedono misure sul dispositivo. [Rapporto e decisioni](../../../kernel-mv643xx-physical.md)
