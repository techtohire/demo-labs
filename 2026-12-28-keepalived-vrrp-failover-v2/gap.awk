/bytes from/ {
    t = substr($1,2,length($1)-2) + 0
    split($6, seq, "=")
    n = seq[2] + 0
    if (last && n > last+1) {
        print prev
        printf "Missing replies: %d    Reply gap: %.3f seconds\n", n-last-1, t-before
        print $0
    }
    prev=$0
    last=n
    before=t
}
/packets transmitted/ {print}
