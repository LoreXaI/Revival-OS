# SYS-01 · laboratorio HTTPS

Il render è autonomo rispetto alle ottimizzazioni del servizio e del CGI. Dalla radice del checkout eseguire

```sh
python3 -B tools/sys-01/web-keepalive/variant.py telemetry17-128 buildroot/package/revival-lan-observer/lighttpd.conf
python3 -B tools/sys-01/web-keepalive/check.py wiki/docs/testing/evidence/sys-01/web-keepalive-v1
```

Il primo comando emette una variante del solo template r5 identificato da SHA-256. Il secondo verifica i dati archiviati senza usare la rete. Il profilo base restituisce i byte di ingresso. Le varianti si applicano singolarmente al template, conservano otto connessioni e lasciano invariati moduli, TLS, timeout in lettura e scrittura, autenticazione e gestori degli URL.

## Riproduzione delle prove di concorrenza

Gli script richiedono una copia privata di lavoro in un namespace con la sola interfaccia di loopback, Python 3 e QEMU user ARM926. Non avviarli sul NAS. Dal filesystem p1 della prova, estrarre in una directory temporanea il binario usr/sbin/lighttpd, il loader, le librerie e il modulo mod_openssl.so sotto gli stessi percorsi relativi. Copiare qui i quattro file slots.py, limits.py, profiles128.py e variant.py insieme al template r5 lighttpd.conf. QEMU indica il percorso assoluto di qemu-arm. Usare un certificato di prova effimero con IP SAN di loopback, con chiave privata nella sola directory di prova. Il client verifica cert.pem. Non distribuire le chiavi. Le due risorse statiche public/api/telemetry e public/status.txt contengono ciascuna la riga `{}` con un LF finale.

Creare local.conf con modulo mod_openssl, bind 127.0.0.1, porta 8443, document root assoluta della fixture public, direttive da server.max-connections a server.max-keep-alive-requests incluse e il blocco da ssl.engine fino alla chiusura di ssl.openssl.ssl-conf-cmd del template r5. Risolvere i due percorsi TLS sui file temporanei. Non usare dati, sessioni o servizi esterni.

* slots.py confronta timeout standard, 20 s e 20 s dopo telemetria su otto connessioni aperte in sequenza. A 15 s rinnova solo la prima se è ancora aperta.
* limits.py misura 132 richieste sequenziali per limite poi apre otto connessioni concorrenti e ne rinnova quattro. La memoria qui è quella del processo QEMU sull'host. La prova di memoria pubblicata è separata e usa il PID nel guest ARM.
* profiles128.py confronta timeout 5 s e due politiche per URL. Rinnova a 15 s i quattro collegamenti di indice pari ancora disponibili.

Eseguire gli script separatamente, conservando stdout JSON e stderr per ogni esecuzione. Il tempo dell'ultimo client include connect e negoziazione TLS. Il controllo di continuità con Firefox e la misura nel guest sono verificabili dai rispettivi estratti. Il test statico non riproduce il lavoro dei CGI.

Nel deposito è stata rimossa una riga vuota terminale da profiles128.py e variant.py. Le impronte nei risultati si riferiscono agli script di esecuzione prima di questa normalizzazione.
