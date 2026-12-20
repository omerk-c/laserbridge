pkgname=laserbridge-backend
pkgver=1.0.0
pkgrel=1
pkgdesc='CUPS USB backend for the HP LaserJet 1018'
arch=('any')
url='https://github.com/omerk-c/laserbridge'
license=('MIT')
depends=('bash' 'cups' 'coreutils' 'kmod' 'systemd' 'foo2zjs')
source=('laserbridge' 'LICENSE')
sha256sums=('7a4bf66727053cadb64c46c57b702a8a1cbf56c665c409db49c1d34691d204a8' '5eed7f257e889e4f79b1557d36a13f1fc5224a3ad5a55a40c1588c4539ba1a35')

package() {
  install -Dm700 "$srcdir/laserbridge" "$pkgdir/usr/lib/cups/backend/laserbridge"
  install -Dm644 "$srcdir/LICENSE" "$pkgdir/usr/share/licenses/$pkgname/LICENSE"
}
