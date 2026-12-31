pkgname=laserbridge-backend
pkgver=1.0.0
pkgrel=3
pkgdesc='CUPS USB backend for the HP LaserJet 1018'
arch=('any')
url='https://github.com/omerk-c/laserbridge'
license=('MIT')
depends=('bash' 'cups' 'coreutils' 'util-linux' 'kmod' 'systemd' 'foo2zjs')
source=('laserbridge' 'LICENSE')
sha256sums=('25a20be4ad716ee5bc3735422d75b67f72d7ae06b3d2b5391ec7451d1505327c' '5eed7f257e889e4f79b1557d36a13f1fc5224a3ad5a55a40c1588c4539ba1a35')

package() {
  install -Dm700 "$srcdir/laserbridge" "$pkgdir/usr/lib/cups/backend/laserbridge"
  install -Dm644 "$srcdir/LICENSE" "$pkgdir/usr/share/licenses/$pkgname/LICENSE"
}
