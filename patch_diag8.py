# patch_diag8.py - turn on many more engine log channels (FLog/DFLog names taken from RCCService.exe) and the
# debug flag for a local RCC connection. Names this build doesn't know are ignored by the RCC.
# Run in the aglet2 folder AFTER patch_diag7.py:  py patch_diag8.py     (backup: server.py.before_diag8)
import pathlib, sys
p = pathlib.Path(__file__).with_name('server.py')
raw = p.read_bytes().decode('utf-8')
if 'diag8' in raw:
    print('already applied'); sys.exit(0)
nl = '\r\n' if '\r\n' in raw else '\n'
old = "                d[pre + k] = '0'" + nl + "        return d"
if raw.count(old) != 1:
    print('Anchor not found exactly once (run patch_diag7.py first):', raw.count(old)); sys.exit(1)
names = ('Network NetworkJoin NetworkReplicator NetworkPeer NetworkSchema NetworkReadItem NetworkStreaming NetworkCache '
         'NetworkOwnership Replicator Replication ReplicationCall ClientReplicator ServerReplicator ReplicatorAdded '
         'RakNet Raknet RakNetDisconnect RakNetExploit Join ServerJoin ClientJoin_All JoinConfigLog JoinTimeCounters '
         'Hash HashRejected HashStats HashNew HashLocal HashMisc HashGold Security SecurityKey SecurityKeyDuringJoin '
         'SecurityKeyMismatch SecurityKeyRejected SecurityMismatch SecurityDev SecurityException SecurityDataUpdater '
         'Kick ServerLuaKick ServerDisconnectReason Disconnect DisconnectReport2 ClientDisconnectReason PlayerDisconnecting '
         'Players PlayersService PlayerAdded PlayerAddedEarly PlayerRemoving PlayerInstalled PlayerConnecting PlayerConnect '
         'Ticket TicketProcessed Authentication ClientLoad ClientNetwork NetPmc NetPmcError NetPmcPending PmcModified '
         'DataModel DataModelJob DataModelArbiter Player PlayerlessDuringJoin ServerPlayerFilterConfig').split()
new = ("                d[pre + k] = '0'" + nl +
       "        # diag8: more log channels" + nl +
       "        for n in %r:" % (' '.join(names),) + ".split() if False else " + "None:" + nl)
# simpler: build the lines explicitly
lines = [
 "                d[pre + k] = '0'",
 "        # diag8: more log channels, plus the local-RCC debug flags",
 "        for n in %r.split():" % (' '.join(names),),
 "            d['FLog' + n] = '7'",
 "            d['DFLog' + n] = '7'",
 "        d['FFlagDebugLocalRccServerConnection'] = 'True'",
 "        d['DFFlagDebugLocalRccServerConnection'] = 'True'",
 "        d['DFFlagDebugDisableTimeoutDisconnect'] = 'True'",
 "        d['FFlagDebugDisableTimeoutDisconnect'] = 'True'",
 "        return d",
]
p.with_name('server.py.before_diag8').write_bytes(raw.encode('utf-8'))
p.write_bytes(raw.replace(old, nl.join(lines)).encode('utf-8'))
print('patched; backup is server.py.before_diag8')
