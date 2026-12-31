# LaserBridge 1.0.0

HP LaserJet 1018 için Linux üzerinde çalışan bağımsız CUPS bağlantı betiği. Baskı verisini Foomatic/foo2zjs üretir; LaserBridge USB cihazını bulur, gerekiyorsa firmware yükler ve hazır veriyi gönderir.

## Kurulum (CachyOS / Arch)

Bu adımlar yeni, elle yönetilen kurulumlar içindir. Çalışan bir kurulum varsa
önce [paket sahipliğini ve bağımlılıkları](package-validation.md) denetle.
Başka paketin yönettiği dosyayı değiştirme. Bir çakışma varsa dur ve mevcut
kuyruğu koru. Yalıtılmış paket testi için `bash tests/package_lab.sh` kullan.

Önce CUPS, uygun foo2zjs filtreleri ve PPD, usb_printerid ve yasal kaynaktan edinilmiş yazıcıya uygun sihp1018.dl firmware dosyası hazır olmalıdır. Firmware konumu: /usr/lib/firmware/hp/sihp1018.dl. Firmware dağıtılmaz.

```sh
bash -n laserbridge
sudo bash tools/install.sh
sudo systemctl enable --now cups.service
sudo systemctl restart cups.service
LC_ALL=C lpinfo -v
```

http://localhost:631/admin üzerinden laserbridge:/1018 cihazı ile HP LaserJet 1018 Foomatic/foo2zjs-z1 modelini seç. Kuyruk adı LaserBridge1018 olabilir. Birden fazla 1018 bağlıysa yerel kuyruğu [USB portuna bağla](usb-profiles.md).

Teşhis: `bash tools/diagnose.sh` (sistem değişikliği yapmaz).
Türkçe yerel ayarında CUPS yazıcı listeleme sorunu varsa `LC_ALL=C.UTF-8 lpstat -t` ile test et. Uygulamanın tamamen yeni sürecinde aynı ortamı kullan. CUPS #1884 numaralı hata kaydını incele.

Elle kurulan backend’i kaldırmadan önce hiçbir kuyruğun onu kullanmadığını
doğrula. Yalnızca kendin oluşturduğun test kuyruğunu kaldır. Ardından
`sudo bash tools/uninstall.sh` çalıştır. Paketle kurulan dosyaları kendi paket
yöneticisiyle yönet. CUPS yeniden başlatmasını bakım zamanına planla.

Bu sürüm deneysel olup başka modellerde ve dağıtımlarda donanım testi yapılmamıştır. MIT lisansı yalnızca proje kodu ve belgeleri içindir.
