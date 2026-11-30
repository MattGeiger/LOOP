#!/bin/bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Matt Geiger, Temple Consulting, LLC.
# Quick deploy to the loop-pios VM while working on the windows: copy src/ over the installed package and restart
# the player. No .deb build. Close Staff Display Tools first; it picks up the new code when next opened.
# Needs a set-up VM with LOOP installed, and work/ssh_config (Host vm) and work/test-password.txt.
set -euo pipefail
P="$(cd "$(dirname "$0")" && pwd)"; SRC="$P/../../src"; W="$P/work"
cd "$W"
tar -C "$SRC" --exclude=__pycache__ -czf deploy.tgz .
scp -F ssh_config -q deploy.tgz vm: && rm deploy.tgz
ssh -F ssh_config vm "sudo -S -p '' sh -c '
  rm -rf /tmp/loop-deploy && mkdir /tmp/loop-deploy && tar -xzf /home/loop/deploy.tgz -C /tmp/loop-deploy &&
  rm /home/loop/deploy.tgz && cd /tmp/loop-deploy &&
  for f in *.py; do install -m 755 \"\$f\" /usr/lib/loop/; done &&
  cp -R help/. /usr/lib/loop/help/ && cp -R icons/. /usr/lib/loop/icons/ && rm -rf /tmp/loop-deploy'" < test-password.txt
ssh -F ssh_config vm 'XDG_RUNTIME_DIR=/run/user/$(id -u) systemctl --user restart loop-player'
echo "deployed"
