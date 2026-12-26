# Lettore ETH-06 per P4 derivata

Profilo di laboratorio per la p1 `a9cf1df4` sul NAS H3. Parte dal [lettore SD1](../standby_diagnostic/README.md). Si usano una directory nuova e lo stesso protocollo binario. Il programma legge a richiesta. Nessun avvio di servizi o del banco durante la preparazione.

Il lettore conserva aperti i descrittori di gate e gate-proof per un campione. Valida linee canoniche, inode, filesystem, proprietà, numero di collegamenti, permessi, orologio, decisioni e cinque ultime revisioni di blocco. Passa al lettore RAID la stessa riga letta dal descrittore trattenuto. Controlla di nuovo contenuti e identità dei percorsi prima di accettare il campione. `pending`, overflow, cambio di inode durante la lettura e errori di osservazione restano veti. Nessuna attesa o seconda possibilità.

Fra campioni dello stesso processo rifiuta regressioni, riscritture della stessa revisione e cambiamenti dell'ultima decisione bloccante di qualsiasi classe. Una pubblicazione coerente successiva può avere lo stesso secondo di uptime. I marcatori transitori scomparsi tra due verifiche senza lasciare una revisione bloccante restano inosservabili. Nessuna estensione oltre la vita del processo.

## Riproduzione

Usare una copia di `buildroot/full-system/storage-protection/storage-protection.sh` da `5344b79` per LEGACY e da `857cd0a` per P4. Indicare percorsi assoluti. Definire CC, CPPFLAGS e NETTLE_LIB per la toolchain corrente come per SD1. La directory WORK deve essere assente.

```sh
set -eu
python3 -B prepare.py "$LEGACY" "$P4" "$WORK"
tree=$WORK/source
CPPFLAGS="${CPPFLAGS:-} -DSTORAGE_BARRIER" sh "$tree/protocol/build.sh" fixture "$WORK/fixture"
sh "$tree/protocol/build.sh" fixture "$WORK/plain"
LDFLAGS=-s sh "$tree/protocol/build.sh" device "$WORK/device"
python3 -B "$WORK/regression.py" "$tree" "$WORK/fixture"
python3 -B "$tree/health/check_irq.py" "$WORK/fixture"
python3 -B "$WORK/check_overlap.py" "$tree" "$WORK/fixture"
python3 -B check.py "$WORK" "$WORK/fixture"
```

Per ARM aggiungere `qemu-arm -cpu arm926 -L "$SYSROOT"` subito prima dell’ultimo argomento dei quattro test.

Il confronto di costo usa `../standby_diagnostic/check_cost.py` con l’albero P4, il vecchio binario fixture SD1 e quello P4 senza barriere. In questo confronto le etichette original e sd1 indicano rispettivamente SD1 e P4. I file di prova sono sintetici. Le quattro impronte di produzione, il decoder e i lettori per il banco richiedono un vincolo esterno al boot e alla root. Il binario device non si esegue nelle prove di questa directory.
