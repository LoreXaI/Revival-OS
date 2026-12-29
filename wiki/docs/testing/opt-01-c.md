# Quali modifiche di OPT-01 passano alla verifica sul Kirkwood?

**La selezione offline propone S1-CTR a limite READ invariato e MC-14 come correzione separata.** Il ramo `experimental/opt-01-c` conserva il kit di prova sulla [1.91 con LDMIA-U](raid1-191.md), base `a8ee03e`. Nessuna patch è attivata nel firmware da questo ramo. La verifica della composizione integrata e la misura su TS-419P+ restano aperte.

## Risultati che motivano la scelta

| Percorso | Riscontro | Decisione |
|---|---|---|
| Samba S1-CTR | Su 49 READ da 1 MiB la preparazione dei prefissi passa da 3.211.558 chiamate a 441. Nel confronto a 8 MiB senza scritture MD concomitanti la banda aumenta del 2,25% e la CPU globale per MiB diminuisce del 2,00%. | Verificare su CESA a parità di READ e carico. |
| APP01 | Con CTR il limite da 1 MiB riduce i massimi ma perde il 12,62% e il 9,95% di banda nei due ordini. Cambia anche il numero di richieste in volo. | Conservare il limite da 8 MiB. |
| rTorrent MC-14 | Su 1 MiB allineato il preload esplicito attraversa 256 pagine invece di 2. | Verificare il pacchetto corretto mantenendo il preload disattivato. |
| RAID1 ordinario | Su 128 MiB, il riuso riduce le chiamate per gli oggetti da 11.443 a 176. La cache BIO porta quelle dei due allocatori da 11.443 e 15.786 a 0 e 16. Il risparmio CPU globale non si ripete nei due ordini. | Escludere entrambi i prototipi. Rimane il riuso della 0011 per il check. |

La prova SMB comprende nove GET e nove PUT in un solo avvio ARM926 con AF_ALG software. Le prime due finestre includono scritture concorrenti. Il kit conserva anche i risultati negativi per raccolta e buffer Samba, anticipo di lettura e ReadyMedia. Per NFS manca il massimo effettivo del server sulla nuova immagine fisica.

## Come riprodurre la selezione?

Dalla radice del [commit del kit](https://github.com/LoreXaI/Revival-OS/tree/ceb64839bbca827620b6d11ceb275f6af2781c30/tools/opt-01/c) eseguire `python3 -B tools/opt-01/c/replay.py` con Python 3.11 o successivo. Il comando verifica le impronte e ricalcola gli esiti dagli estratti senza rete o dispositivi. Le nuove misure richiedono gli ingressi privati indicati nei README. Le prove RAID1 usano soltanto dischi sintetici sacrificabili. Per mantenere il riferimento basta conservare i pacchetti della base.

[Misure per ordine e profilo](evidence/opt-01-c/v1/misure.json) · [Manifesto e fonti](evidence/opt-01-c/v1/manifest.json) · [Impronte](evidence/opt-01-c/v1/SHA256SUMS.txt)

Nel JSON RAID, `ar/r` indica il riferimento, `ao/o` il riuso degli oggetti e `ab/b` la cache BIO. Le tre colonne dei conteggi seguono l’ordine oggetto, clone amministrativo e BIO dei membri. I suffissi 0 e 1 identificano andata e ritorno. Per DOM, D indica file distinti e U lo stesso inode. A cura la sintesi in main alla decisione di integrazione.
