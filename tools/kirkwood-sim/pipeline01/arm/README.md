# PIPELINE-01 · Dove si arresta la lettura nel guest?

**ARM926, Linux 6.12.119 GROW512.** Il codice esamina il marcatore anche quando il folio non è pronto. Nelle finestre da 512 KiB consecutive osservate, però, i primi 384 KiB della finestra precedente hanno già attraversato la lettura locale o l'actor di splice prima del marcatore successivo. Questo vincolo sul file lascia spazio alla sovrapposizione con consegne ancora in coda. La ricezione del client e il transito sul cavo non si deducono dal ritorno dell'actor.

## Prova e confini

Si riusa la fixture GROW512 trial02, con p1 RC2 67d1d758 montata RO noload, init shell, kernel guest 256 MiB e .config 50f26a7e. Modulo RAID1 LDMIA-U 6ec4adcd invariato. Il lanciatore OPT-01/02 verifica ABI, impronta, nota GNU, arresto, riassemblaggio, rimontaggio RO e controllo ext4. Nessuna interfaccia host. Sono letture su un file ext4 di 40 MiB su md0 sintetico con due membri, metadata 1.0, anticipo 128 KiB. Ogni dose espelle le cache, legge 20 MiB e confronta tutti i byte con il payload noto. Il dataset è inferiore alla RAM. Queste prove non studiano il ricambio della cache o la pressione.

* local usa read a 128 e 256 KiB. drain e queue usano sendfile su socketpair AF_UNIX e verificano FIONREAD prima di ogni chiamata. Il medesimo processo consuma subito oppure mantiene 512 KiB non letti dopo la rampa. È una coda di consegna osservabile senza variabilità della rete.
* nfs usa il client nel guest, loopback TCP, NFSv3 N256, due worker, mount rsize 262144. Si leggono i delta RPC READ in mountstats tra le dosi. I due lettori da 128 e 256 KiB hanno prodotto rispettivamente 161 e 81 READ per 20 MiB nei quattro boot ordinari, con anticipo possibile oltre la dose. I worker condividono la cache del server. I loro eventi sono aggregati e non viene ricostruita una relazione uno a uno fra RPC, thread e BIO.
* run1 e run3 senza limite. run2 e run4 impongono in QEMU 16 MiB/s di lettura per membro per rendere osservabili le attese. Il limite accetta raffiche e non riproduce la meccanica di un HDD. Offset iniziale 0 in run1 e run2, +128 KiB in run3 e run4. I confronti sono funzionali. I tempi del guest con sonde non sono stime della banda o dei ritardi del Feroceon.

## Che cosa misura il riduttore?

PLX riporta ns monotoni, evento, indice assoluto in pagine da 4 KiB e due valori dipendenti dall'evento. Solo il file di prova, da pagina 3968 inclusa a 4864 esclusa, cioè fra 15,5 e 19 MiB. Le righe sono estratte dopo ogni dose da dmesg. EDGE riporta ns iniziali e finali del richiedente, pagina assoluta e byte in attesa sul ricevitore AF_UNIX. Per gli altri percorsi l'ultimo campo non è applicabile.

| Evento | Punto di osservazione e valori |
| --- | --- |
| marker | filemap_get_pages prima di filemap_readahead, flag uptodate e pagine residue |
| grow | page_cache_async_ra prima della richiesta di 128 pagine, prima pagina richiesta e indice atteso successivo |
| bio | ext4 prima di submit_bio, pagine e settore logico. Non è un comando già emesso al disco |
| wait | prima di folio_put_wait_locked, uptodate e count. Non prova deschedulazione |
| end | ext4 prima di folio_end_read, stato e zero, campionato ogni 16 pagine |
| copy, pipe | subito dopo copy_folio_to_iter o splice_folio_into_pipe ogni 16 pagine, byte trasferiti e count residuo dopo la copia o len prima del decremento |
| actor | dopo il ritorno dell'actor, byte e len residuo prima di includere questo tratto |

Nella versione ordinaria 78 marker sono osservati con uptodate a zero. In 71 casi la sequenza locale è marker, submit di un BIO ext4, ingresso in wait sul marker, end dello stesso folio. È un ordine temporale aggregato. In particolare i due worker NFS possono intercalarsi. Nelle finestre consecutive mature, 113 su 113 hanno il marker già pronto dopo il passaggio dei 384 KiB iniziali. Non c'è contraddizione. Il batch di filemap può fermarsi al primo folio non pronto **prima** di raggiungere il marker, mentre il marker del tratto nativo da 128 KiB è all'inizio della finestra.

mature richiede un altro GROW 128 pagine prima e un BIO ext4 da 128 pagine che inizia 96 pagine prima del marcatore corrente. previous384 richiede sei actor da 64 KiB ritornati prima del marker, oppure il ritorno della chiamata read precedente che termina in quel punto. I 384 KiB misurano il progresso lato file. In queue anche 512 KiB già consegnati al socket sono ancora da consumare. In 108 su 111 coppie valutabili il tratto residuo di 128 KiB presenta almeno una copia campionata o un ritorno dell'actor tra submit del BIO successivo ed end del suo primo folio. tail_seen indica la presenza di quell'evento, non il volume già trasferito. Per due marker manca l'inizio del nuovo BIO nell'intervallo osservato.

## Controprova della fase

Solo nel secondo guest si applica il predicato alternativo di pipeline01.phase a parità di sonde. I due boot sono senza limite QEMU. Su entrambe le configurazioni sendfile e sul client NFS con letture da 256 KiB si osserva il risultato seguente.

| Offset iniziale | Primo GROW ordinario | Primo GROW variante | Posizione nel blocco da 256 KiB |
| --- | ---: | ---: | --- |
| 0 | 4128 | 4128 | 128 → 128 KiB |
| 128 KiB | 4176 | 4208 | 192 → 64 KiB |

actor_left_kib è il residuo **incluso** il tratto corrente. Nel secondo caso aumenta da 64 a 192 KiB. La variante posticipa di 32 pagine il primo GROW e sposta il marcatore in un'altra chiamata. La distanza fra concessioni consecutive resta di 128 pagine. Questa geometria non dimostra un aumento di banda. Il read locale da 256 KiB non ha concessioni, con req=64 pagine oltre il vincolo 32. Il percorso splice presenta richieste residue da 16 pagine per il pipe. Le acquisizioni NFS possono perdere la crescita o attivarla a indici diversi. In particolare il lotto ordinario con limite mantiene 161 e 81 RPC ma il numero di GROW nel tratto osservato cambia. Non si può attribuire la differenza al solo limite di banda. Il numero di GROW vale per la finestra, non per l'intero trasferimento.

## Replay

Da tools/kirkwood-sim nel worktree, deposito privato originale in out/lab-results/pipeline-01/arm. I due evidence.json vincolano gli script usati, gli ingressi della fixture e le console sintetiche. Confrontare prima i testimoni funzionali nelle repliche, in quanto date di build, tempi, ordine dei worker e metadati possono variare.

~~~sh
R=/home/lore/revival-os
LAB="$R/out/lab-results/pipeline-01"
OLD="$LAB/arm"
nice -n 19 python3 -B -m pipeline01.arm.reduce "$OLD" | cmp - "$OLD/evidence.json"
nice -n 19 python3 -B -m pipeline01.arm.reduce "$OLD/phase" phase | cmp - "$OLD/phase/evidence.json"
~~~

Per nuovi guest usare una cartella separata. In ordine si indicano root, output kernel, output prova, limitazione QEMU e offset da 128 KiB. Zero disattiva la rispettiva opzione. I moduli e il lanciatore provengono dal deposito GROW512. L'attivazione di phase è limitata al guest separato. Non si collega l'oggetto H3 sperimentale.

~~~sh
G="$(mktemp -d "$LAB/replay.XXXXXXXX")"
PY="$R/out/smb-191-server/env/bin/python"
nice -n 19 python3 -B -m pipeline01.arm.build "$R" "$G"
for n in 1 2 3 4; do
    nice -n 19 "$PY" -B -m pipeline01.arm.guest "$R" "$G" "$G/run$n" $(((n-1)%2)) $(((n-1)/2))
done
nice -n 19 python3 -B -m pipeline01.arm.reduce "$G" > "$G/evidence.json"
nice -n 19 python3 -B -m pipeline01.arm.build "$R" "$G/phase" phase
for n in 1 3; do
    nice -n 19 "$PY" -B -m pipeline01.arm.guest "$R" "$G/phase" "$G/phase/run$n" 0 $(((n-1)/2))
done
nice -n 19 python3 -B -m pipeline01.arm.reduce "$G/phase" phase > "$G/phase/evidence.json"
~~~
