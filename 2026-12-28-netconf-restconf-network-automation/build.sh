set -eu
for source in cligen/d0f96b341cff69cdead42270403ae903667a4b30 clixon/45d442590ccb0bb43c3f2f5fcf3c50bd1fda6da9; do
  name=${source%/*}
  echo "Downloading $name"
  curl -fsSL --retry 4 "https://codeload.github.com/clicon/$name/tar.gz/${source#*/}" -o /tmp/source.tgz
  mkdir "/tmp/$name"
  cd "/tmp/$name"
  tar xzf /tmp/source.tgz --strip-components=1
  set -- --prefix=/usr/local --sysconfdir=/etc
  if [ "$name" = clixon ]; then set -- "$@" --with-restconf=native --enable-http1; fi
  echo "Checking what $name needs"
  ./configure "$@" >/tmp/$name.log 2>&1
  echo "Building $name"
  make -j3 >>/tmp/$name.log 2>&1
  echo "Installing $name"
  make install >>/tmp/$name.log 2>&1
done
echo "Both programs installed under /usr/local"
