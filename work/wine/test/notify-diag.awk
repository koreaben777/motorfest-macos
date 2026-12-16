# Check the synthetic EXE/DLL pair. Never echo the log being checked.
{ sub(/\r$/, "") }
/^DIAG-CONTROL-PASS$/ { complete++ }
/:trace:harderror:/ { bad = 1 }
/:trace:notifydiag:/ {
    split($1, fields, ":")
    key = fields[2] ":" fields[3]
    if ($2 == "protect" && NF == 3 && !events) {
        if ($3 == "c000002d") rejected[key] = 1
        if ($3 == "00000000" && rejected[key]) accepted[key] = 1
    }
    if ($2 == "service") {
        if (!events) origin = key
        if (key != origin || !accepted[key] || $3 != "50000018" || events % 2) bad = 1
        events++
    }
    if ($2 == "reporter") {
        if (key != origin || !(events % 2) || $3 != (events == 1 ? "image" : "library") ||
            $4 != "frames" || $5 !~ /^[1-8]$/ || $6 != "dispatch" || $7 != "1") bad = 1
        events++
    }
}
END {
    if (bad || complete != 1 || events != 4) exit 1
    print "notifydiag PASS"
}
