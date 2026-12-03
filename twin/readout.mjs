export function frameAt(rows, t) {
  let lo = 0,
    hi = rows.length;
  while (lo < hi) {
    const m = (lo + hi) >>> 1;
    if (rows[m].time <= t) lo = m + 1;
    else hi = m;
  }
  return lo - 1;
}

export function frameReading(row, sensor) {
  if (!row) return 'No sample yet';
  const timing = row.mask & (1 << sensor) ? row.sensors[sensor][6] + ' µs' : 'stale';
  const repeated = row.flags & (0x100 << sensor) ? ' · repeat' : '';
  const overrun = row.flags & 4 ? ' · acquisition overrun' : '';
  return 'Seq ' + row.sequence + ' · ' + timing + ' · ' + row.transport + repeated + overrun;
}

export function participantReading(recorded, anatomy) {
  return recorded?.participant ? 'mocap participant ' + recorded.participant : 'anatomy participant ' + anatomy;
}
