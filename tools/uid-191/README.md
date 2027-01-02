# UID-191 · Aggiornamento dei soli eseguibili della RC2

La [correzione degli account](../../wiki/docs/testing/accounts.md) riguarda il gestore nativo, l'accesso Samba, il servizio SFTP e il broker web. Il numero di versione resta 1.91-rc2 nei due versi. Per distinguere le immagini usare l'impronta integrale della p1, mai la sola etichetta. Kernel E256-M16, NOR e servizi estranei alla correzione sono fuori dal pacchetto.

## Riproduzione locale

Servono il deposito privato Buildroot con la toolchain ARM, gli header del broker, Jansson, e2fsprogs e la p1 originale qualificata. Il comando legge le librerie dalla copia dell'immagine, lavora in cartelle nuove e produce file senza firma. Non accede al dispositivo.

```bash
set -eu
umask 077
export LAB="$PWD/out"
. "$LAB/rc-int-01-v2/a/env"
export WEB_HEADERS="$LAB/lab-results/dashboard-baie-preview/qemu-web/header"
base="$LAB/lab-results/smart-final-01/a/rc2/release/candidate.ext4"
work=$(mktemp -d)
bash tools/uid-191/build.sh "$base" "$work/stage" > "$work/elf.sha256"
python3 -B tools/uid-191/compose-rc2.py "$base" "$work/stage" "$work/release"
echo "b87a22aaac4ffdcdbd29cf46bebe85b801e5c11dcce345d8e762ce94fc319df3  $work/release/candidate.ext4" | sha256sum -c -
```

La ricetta confronta l'albero con la RC2 originale `67d1d758be6438b27b4cd1c7557769adea70c3e721fdeed8bbe7e27ac8203bfa`, verifica i modi dei quattro file, la corrispondenza con gli ELF di ingresso, il filesystem, il digest originale e la ricostruzione dei blocchi. Il manifesto locale è `release/p1.json`. La firma specifica del dispositivo e la verifica delle immagini diretta e inversa avvengono separatamente.

## Compatibilità al riavvio

Sulla vecchia p1 limitare la verifica in RAM alla lettura. Prima di assegnare UID oltre 3031 installare la p1 corretta e verificarne l'avvio, la pubblicazione degli account e la presenza di un amministratore. Il solo cambio del binario su disco non aggiorna un broker già residente.

Per tornare alla p1 precedente, mentre è ancora in esecuzione la versione nuova, chiudere le sessioni estese, revocare le concessioni e i collegamenti SMB e SFTP e ritirare gli utenti con UID oltre 3031. Controllare compatibilità del registro, proiezione e amministratore prima del passaggio. Preservare le prenotazioni numeriche. Se non è possibile soddisfare queste condizioni, conservare o ripristinare la p1 compatibile. Non svuotare il registro per avviare il provisioning iniziale.
