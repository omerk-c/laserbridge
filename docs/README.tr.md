# LaserBridge 1.0.0

HP LaserJet 1018 için Linux üzerinde çalışan bağımsız CUPS bağlantı betiği. Baskı verisini Foomatic/foo2zjs üretir; LaserBridge USB cihazını bulur, gerekiyorsa firmware yükler ve hazır veriyi gönderir.

## Kurulum (CachyOS / Arch)

Önce CUPS, uygun foo2zjs filtreleri ve PPD, usb_printerid ve yasal kaynaktan edinilmiş yazıcıya uygun sihp1018.dl firmware dosyası hazır olmalıdır. Firmware konumu: /usr/lib/firmware/hp/sihp1018.dl. Firmware dağıtılmaz.

```sh
bash -n laserbridge
sudo bash tools/install.sh
sudo systemctl enable --now cups.service
sudo systemctl restart cups.service
LC_ALL=C lpinfo -v
```

http://localhost:631/admin üzerinden laserbridge:/1018 cihazı ile HP LaserJet 1018 Foomatic/foo2zjs-z1 modelini seç. Kuyruk adı LaserBridge1018 olabilir.

Teşhis: `bash tools/diagnose.sh` (sistem değişikliği yapmaz).
Türkçe yerel ayarında CUPS yazıcı listeleme sorunu varsa `LC_ALL=C.UTF-8 lpstat -t` ile test et. Uygulamanın tamamen yeni sürecinde aynı ortamı kullan. CUPS #1884 numaralı hata kaydını incele.

Kaldırma: önce sadece oluşturduğun yazıcı kuyruğunu kaldır, sonra `sudo bash tools/uninstall.sh` ve `sudo systemctl restart cups.service`.

Bu sürüm deneysel olup başka modellerde ve dağıtımlarda donanım testi yapılmamıştır. MIT lisansı yalnızca proje kodu ve belgeleri içindir.
