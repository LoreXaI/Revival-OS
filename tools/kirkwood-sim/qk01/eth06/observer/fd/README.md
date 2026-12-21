# ETH-06 F0 · La verifica del listener segue lo stesso ordine?

La revisione 3 verifica la lista completa prima di leggere i link e ordina i nomi come il glob della [shell di riferimento](../protocol/listener-v3.sh) con LC_ALL=C. Il precedente readdir poteva trovare il socket prima di un errore che la shell avrebbe incontrato. La shell v2 tollerava anche un errore in un link visitato.

La radice procfs è presa in prestito. Il chiamante attesta PID, starttime, inode TCP e limite, oltre ai vincoli su eseguibile, gruppi e client nel [lettore dei listener](../listener/README.md). La funzione mantiene aperta la directory del processo e controlla PID e campo 22 di stat prima e dopo tramite due aperture, stesso dispositivo e inode. Le letture non sono atomiche. Un cambio e ritorno fra controlli può sfuggire.

La lista ammette al più 1.024 nomi canonici da 0 a INT32_MAX. Un buffer sullo stack di 11.264 byte conserva i nomi in ordine lessicografico. Una lista eccessiva o non canonica invalida la prova anche con il positivo in testa. Un errore di readlinkat su una voce visitata interrompe il controllo. Sul primo positivo occorrono due letture concordi. Nessun altro link viene letto dopo la conferma. Solo il codice di uscita zero permette di continuare.

## Riproduzione

Dalla cartella con Python, compilatore C11 e linker GNU, eseguire i comandi separatamente. Per la seconda riga servono compilatore ARM e QEMU user. I file temporanei sono alberi sintetici locali. Le colonne shell e shell_calls si riferiscono al solo ciclo storico permissivo, per mostrare dove cambia il comportamento. I guasti iniettati dal linker agiscono sul C. Il confronto con la shell aggiornata usa invece [common.py](../protocol/common.py).

~~~sh
python3 -B test.py | cmp - result.txt
CC="$ARM_CC" python3 -B test.py "$QEMU" -cpu arm926 | cmp - result.txt
sha256sum -c SHA256SUMS
~~~

Le 38 righe di prova coincidono su host e ARM926. Le colonne stat_reads, examined, link_reads e confirmed contano tentativi su stat, link visitati, letture dei link e conferma del positivo. Una conferma resta visibile se fallisce il controllo finale di identità. Il costo su H3 rimane da misurare.
