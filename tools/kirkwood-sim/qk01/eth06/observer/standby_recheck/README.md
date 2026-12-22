# Rilettura di gate dopo il veto SD1

**Decisione sperimentale del 22 dicembre 2026. Si conserva il veto.**
Un solo cambio di generazione osservato ai bordi è compatibile con due
pubblicazioni di gate successive, una delle quali interdice il lavoro.
La rilettura completa vede lo stato ripristinato. La prova non identifica
la causa del blocco storico 02.

## Controprova

Si confrontano `equal` con `unsafe_recovery` e `newer` con `unsafe_newer`.
La prima coppia mantiene il timestamp iniziale, la seconda lo fa avanzare
di un secondo. In ciascuna coppia coincidono tutti i campi decisionali
delle due letture, dopo aver rappresentato le generazioni con il loro
ordine di comparsa. I tempi di esecuzione restano separati.

1. Il lettore completa un campione sano. Nella richiesta successiva una
   barriera di test lo ferma dopo il corpo delle verifiche e prima del
   controllo finale dell'inode.
2. Nel controllo positivo il valutatore nativo pubblica lo stato ordinario.
   Nel caso avverso le due viste sintetiche dei mount diventano vuote.
   Il valutatore pubblica una decisione con il bit di blocco attivo.
   Il wrapper di test restituisce EIO solo per il rename finale di history.
   Il file gate è già visibile, la richiesta resta pending.
3. Le viste dei mount tornano normali. Il comando nativo drain rielabora
   la stessa richiesta. Pubblica una decisione ordinaria, registra una
   sola ricevuta in più e svuota pending. Il testimone esterno ha visto
   entrambe le versioni. Il lettore ancora sospeso non ha potuto farlo.
4. Si libera la barriera. SD1 rileva il cambio di inode. Nello stesso
   processo e sulla stessa richiesta, il codice di prova richiama una
   sola volta l'intera funzione observe. La prima risposta negativa è
   conservata e il processo esce sempre con errore. Nessun dato di prova
   entra nel runner.

I [passaggi di pubblicazione e recupero](https://github.com/LoreXaI/Revival-OS/blob/5344b79185b401789551d58f9d736167f8036b97/buildroot/full-system/storage-protection/storage-protection.c#L1183-L1284)
e le [ricevute per generazione](https://github.com/LoreXaI/Revival-OS/blob/5344b79185b401789551d58f9d736167f8036b97/buildroot/full-system/storage-protection/generation.h#L116-L174)
spiegano il risultato. L'ID deriva dal clock di avvio e cresce fra richieste.
La distanza numerica fra due ID non conta le pubblicazioni. Il formato v1
di gate non incorpora ID o contatore di tutti i rename. Anche un confronto
con il numero di ricevute confermate non risolve il caso del commit fallito.

## Perimetro

- Il profilo SD1 di origine resta intatto. Il generatore richiede una
  directory nuova e vieta la compilazione della derivazione in modalità
  device. Il test usa un singolo processo lettore con una radice temporanea.
  Il valutatore usa esclusivamente il suo argomento di laboratorio.
- Il lettore conserva il contenuto effettivamente letto e lo confronta con
  il descrittore trattenuto, inclusi tipo, proprietario del test, gruppo,
  modo 0644 e link singolo. Controlla il risultato interno anche se coperto
  dal veto finale, la continuità con il campione precedente, marcatori e
  identità. Il primo esito diverso da GATE_INODE isolato esclude la seconda
  osservazione. INPUT_INODE resta bloccante. La verifica della seconda
  lettura comprende anche stabilità, freschezza, versione, tutti i bit e
  timestamp non regressivo. Un secondo cambio di inode termina la prova.
- Il limite di osservazione sintetico è la scadenza salute di 9 s dalla
  risposta precedente assumendo una richiesta a +4 s. La verifica impone
  un solo termine a +5 s dalla richiesta, inclusa la barriera. Gli estremi
  sono provati anche a −1 ns, al limite e a +1 ns. Il supervisore reale
  può avere meno margine per altri vincoli. Non si dimostrano tempi H3,
  custodia completa o comportamento fisico di RAID e dischi.
- In `observations` i codici di esito, i marcatori SD1 e gli istanti delle
  letture restano distinti dal testimone esterno `publisher`. Quest'ultimo
  elenca solo le chiamate al programma, incluse quelle con guasto imposto.
  Gli altri casi iniettano direttamente variazioni nella fixture. Le
  generazioni sono ordinali locali, i tempi sono relativi alla richiesta.
  `endpoint_rule` descrive la decisione ipotetica con sole due letture.
  `admitted` resta falso anche nei casi che avrebbero consentito di proseguire.

## Riproduzione

Eseguire da questa directory con Python 3, Linux e le dipendenze del
[lettore SD1](../standby_diagnostic/README.md). Impostare PUB alla directory
buildroot/full-system/storage-protection della revisione citata, HOST_JSON
al prefisso Jansson nativo e P1 alla root ARM di test. Servono toolchain e
Nettle per le due architetture. Definire le variabili HOST_CC, ARM_CC,
HOST_CPPFLAGS, ARM_CPPFLAGS, HOST_LDFLAGS, ARM_LDFLAGS, NETTLE_LIB e QEMU_ARM
per il proprio ambiente.

```sh
set -eu
d=$(mktemp -d)
python3 -B prepare.py "$PUB/storage-protection.sh" "$d/tree"
"$HOST_CC" -std=c11 -O2 -Wall -Wextra -Werror -I"$HOST_JSON/include" \
    "$PUB/storage-protection.c" history_fault.c -Wl,--wrap=rename \
    "$HOST_JSON/lib/libjansson.a" -o "$d/eval"
export NETTLE_LIB
CC="$HOST_CC" CPPFLAGS="$HOST_CPPFLAGS -DSTORAGE_BARRIER" LDFLAGS="$HOST_LDFLAGS" \
    sh "$d/tree/protocol/build.sh" fixture "$d/host"
CC="$ARM_CC" CPPFLAGS="$ARM_CPPFLAGS -DSTORAGE_BARRIER" LDFLAGS="$ARM_LDFLAGS" \
    sh "$d/tree/protocol/build.sh" fixture "$d/arm"
python3 -B check.py "$d/tree" "$PUB" "$d/eval" "$d/host" > "$d/host.json"
python3 -B check.py "$d/tree" "$PUB" "$d/eval" "$QEMU_ARM" -cpu arm926 -L "$P1" "$d/arm" > "$d/arm.json"
python3 -B compare.py "$d/host.json" "$d/arm.json"
```

Le prove confrontano due lettori con lo stesso valutatore host. Le durate
variano fra esecuzioni. Il costruttore delle fixture e il protocollo
delle barriere non richiedono un NAS, un volume montato o accessi di rete.
