# RAID1-READ-02 · Quale segnale basta?

Base c48b8be, candidata a6c926c, Metodo 1.1 main cde24dfb. Il guest usa
ARM926 UP a 100 Hz, 256 MiB, ext4 RAID1, uscita su loopback. Prima delle
prove, modello e controlli locali restano distinti.

Confronto dose 264 MiB fredda. Riferimenti globali 128, 512 e 1024 KiB.
SEQ immediato dovrebbe aggregare ma anticipare anche su stop precoce.
SEQ dopo 16 MiB dovrebbe conservare REF fino a quella soglia. Su BDI 128
il massimo nominale è solo 256. Sulla prova separata di crescita VFS
dopo 16 MiB di storia in cache mi aspetto più aggregazione senza cambiare
il BDI. La storia in cache non identifica un lettore. Controesempio
esplicito con seconda apertura. Verificare anche la persistenza dopo
NORMAL, una lettura breve lontana e l'ordine delle dosi.

NFS N256, due worker, file con pattern per posizione, confronto diretto
e inverso 128, 512, 1024, crescita 512, 1024, 8192 senza e con RR4.
RR e controllo nativo devono avere identica politica di crescita.
Il gesto locale è interessante se la riduzione di letture raggiunge almeno
il 75% di quella del miglior globale nelle due direzioni, con eccesso sui
primi 16 MiB entro 16 KiB da REF (metadati). Oltre questa soglia riportare
la causa senza cambiare la regola. Per sostituire una politica nativa
richiedere un vantaggio addizionale, correttezza, nessun errore e tenuta
delle code. Il guest ha valore di meccanismo. Nessuna promozione da tempi
emulati. Sul ferro mantenere le tolleranze AA e di risoluzione di READ-01
nei due ordini, includere secondo lettore, abbandono e rientro.
Nessuna variazione al NAS o alla candidata.
