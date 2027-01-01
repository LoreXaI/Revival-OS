# Letture di stato evitabili

Variante indipendente, esclusa dagli ELF r3. Il membro reuse era soltanto
assegnato in observe(). La finestra effettiva resta di 15 s. Dopo il
controllo energetico la lettura di notice-probe è necessaria solo con
il disco in rotazione. Nessuna modifica di lock, età, pubblicazioni o ATA.

Dalla radice sperimentale, con una destinazione nuova e privata.

```sh
dest=$(mktemp -d)
git archive HEAD buildroot/full-system buildroot/thermal-autonomy | tar -xf - -C "$dest"
patch=$PWD/tools/opt-04/refine/observations.patch
(cd "$dest" && git apply "$patch" && cd buildroot/full-system &&
    python3 -B storage-health-native/test-thermal.py)
```

Nella prova ABI ARM a -O2 la sezione text totale (size) scende da 47861
a 47477 byte per la policy e da 50144 a 49776 per il profilo energia.
Il BSS cresce di 8 byte. La regressione sintetica include il ritorno
dalla manutenzione. Prima di un'eventuale adozione ripetere i confronti
di composizione, i custodi e il guest. Nessuna stima di tempo risparmiato.
