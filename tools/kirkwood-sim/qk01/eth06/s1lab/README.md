# S1 · Disposizione dei primi lotti

Fixture offline F6, derivata da [f6_s1.sh](../f6_s1.sh). Si parte da Direct con riuso per fase, allo stesso commit e con le stesse patch. Lo script controlla sorgenti e intestazioni, applica la variante solo nella copia locale e richiede `OFFLINE_CHECKS`. Conserva la dimensione massima del messaggio e la regola di ammissione di S1. Nessuna installazione o modifica al kernel.

## Riproduzione

Dalla radice di QK-01, con le variabili del banco SMB `CC`, `HEADERS`, `ROOTFS`, `QEMU` e una cartella di destinazione nuova. Servono gcc con UBSan, libnettle.so.8, i driver AF_ALG AES-NI dell'host e QEMU user per ARM. Per il solo controllo delle tabelle sono sufficienti Python e i cinque CSV indicati sotto.

```bash
bash eth06/s1lab/run.sh "$OUT"
(cd "$OUT" && sha256sum -c SHA256SUMS)
python3 -B eth06/s1lab/check.py "$OUT"
```

- `ops.csv`, `ops-faults.csv` provengono dal binario host con AF_ALG. Per il controllo dell'ABI lo stesso percorso AF_ALG del kernel host viene eseguito dal binario ARM926 in QEMU user. I file `arm-host-afalg*.csv` devono coincidere byte per byte con `ops*.csv`.
- `arm.csv`, `arm-faults.csv` usano il binario ARM926 con Nettle locale. Il binario host con Nettle deve produrre tabelle identiche. Il primo lotto multi-iov è rappresentato da quattro chiamate CBC consecutive sulla stessa catena e conta come una richiesta logica. I contatori di socket restano a zero.
- `pressure.csv` usa il solo host con un eseguibile separato. Intercetta sendmsg e recv, controlla il numero e le lunghezze dei vettori, simula EINTR o riduce SO_SNDBUF sul figlio AF_ALG locale prima di un invio reale non bloccante. La prova richiede un ritorno positivo corto. Capacità effettiva e lunghezza accettata dipendono dal kernel. Per split144 il limite è imposto sul secondo lotto perché il primo ha solo 144 B.

## Geometrie e validazione

Per ciascuna READ intera da 256, 1.024, 2.048 o 8.192 KiB il messaggio ha altri 80 B. La fase CBC antepone 64 B e la fase ECB riserva 16 B. I lotti interni provati sono 122.880, 130.560, 131.040, 131.072, 131.216 e 135.168 B. I due valori immediatamente inferiori a 128 KiB sono esplorativi.

| Modalità | Primo CBC | Seguito |
|---|---|---|
| direct | Raccolta ordinaria di lotto meno 64 B | Payload diretto se allineato a blocchi |
| split144 | 64 B di prefisso più 80 B raccolti | Payload diretto |
| iov | Un sendmsg di quattro vettori, 64 + 64 + 16 + resto del lotto | Payload diretto |
| iov_first128 | Come iov, primo CBC da 131.216 B e primo ECB da 131.168 B | 131.072 B in entrambe le fasi |

Le code da completare con padding vengono raccolte in memoria privata. `borrowed_B` conta i byte del messaggio forniti direttamente alla fase CBC, comprese le intestazioni prestate. La somma con `gather_B` deve ricostruire il messaggio. Restano copie nel kernel, trasformazione in sede, contatori, tag e cancellazione dello spazio di lavoro. La dimensione multipla della pagina non garantisce l'allineamento degli indirizzi.

La verifica differenziale usa l'oracolo CCM lineare originale per tutto il testo cifrato e il tag. A 256 KiB controlla anche la decifratura e il rifiuto delle alterazioni di nonce, AAD, dati e tag. Ogni profilo esegue vettori noti, code non allineate, i 19 rifiuti storici e una richiesta di 131.072 B inclusi gli 80 B di intestazione. Sotto soglia si verifica il ritorno DECLINE con messaggio intatto. Il chiamante Samba e l'effettivo ridirezionamento a un altro provider restano fuori dalla prova.

I sette arresti coprono annullamento precedente, dopo il primo CBC e durante ECB, invii e ricezioni corti nelle due fasi. AF_ALG verifica anche il fallimento di entrambi gli accept. Il primo permette DECLINE senza invio. Dopo l'avvio è obbligatorio DISCARD. La prova concorrente conserva il controllo originale di revoca e pubblicazione su due thread, una volta per modalità. Per iov_first128 cambia il numero atteso di byte già trasformati al secondo ECB, pari a 131.168 meno 16.

Il controllo delle tabelle ricostruisce le lunghezze e confronta i quattro casi Direct da 122.880 B con le due tabelle storiche F6. Le prove non misurano il provider Marvell, il costo del worker sul NAS o la latenza del servizio.
