#!/bin/sh
native_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
media_dir="$native_dir/media"
export LD_LIBRARY_PATH="$media_dir/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
# Conda's build-prefix paths are deliberately replaced with paths relative to this bundle.
PERL5LIB=""
for path in "$media_dir"/lib/perl5/core_perl "$media_dir"/lib/perl5/site_perl "$media_dir"/lib/perl5/*/core_perl "$media_dir"/lib/perl5/*/core_perl/*-thread-multi "$media_dir"/lib/perl5/*/site_perl "$media_dir"/lib/perl5/*/site_perl/*-thread-multi; do
  [ -d "$path" ] && PERL5LIB="$path${PERL5LIB:+:$PERL5LIB}"
done
export PERL5LIB
exec "$media_dir/bin/perl" "$media_dir/bin/exiftool" "$@"
