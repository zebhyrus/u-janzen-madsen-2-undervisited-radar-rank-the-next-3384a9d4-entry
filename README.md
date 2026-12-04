[![make.fun](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/zebhyrus/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4-entry/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/zebhyrus/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4-entry/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

# Undervisited Radar

Program ini membaca satu snapshot game Roblox dan memberi peringkat game
di bawah 25.000 visits yang paling mungkin menembus 100.000 visits dalam
30 hari berikutnya.

Cara kerjanya: tiap deret kunjungan harian dipangkas dulu dari lonjakan
tunggal (winsorize 2,5x median 7 hari sebelumnya), lalu dihitung level
terkininya, kemiringan pertumbuhan log 14 dan 5 hari, rasio favorit,
durasi sesi, umur game, kebutuhan harian menuju 100 ribu, besarnya spike,
dan drift platform dari game-game besar. Dua belas fitur itu, ditambah
tujuh interaksi antar fitur, distandardisasi lalu masuk ke regresi
logistik; game dengan peluang minimal 0,10 dan riwayat minimal 4 hari
kunjungan nonzero diurutkan dari yang tertinggi dan diambil paling
banyak 10. Batas 4 hari itu penting karena estimasi level dan slope
dari 1-3 hari riwayat terlalu berisik: game yang baru muncul sehari
dua hari sering terlihat meledak padahal cuma lonjakan sesaat. Kalau
seluruh snapshot terlihat seperti minggu yang tidak ada breakout sama
sekali (jumlah breakout yang diharapkan di bawah 2,5 di antara game
berriwayat cukup dan median slope game-game itu negatif dalam),
program menjawab dengan daftar kosong, karena satu pick pun di minggu
seperti itu membuat skor nol.

Jalankan dengan:

```sh
python3 main.py
```

Program membaca file `.in` di folder `MAKEFUN_INPUT_DIR` (atau `/input`
kalau variabel itu tidak ada) dan menulis jawaban `.out` dengan nama yang
sama ke `MAKEFUN_OUTPUT_DIR` (atau `/output`). Hanya memakai standard
library Python, tanpa network, dan deterministik.
