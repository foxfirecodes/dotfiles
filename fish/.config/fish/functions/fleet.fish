function fleet
    if not test -f ~/.fleet
        echo "~/.fleet does not exist" >&1
        return 1
    end

    for i in (cat ~/.fleet)
        tput setaf 2
        printf '[%s] ' "$i"
        tput sgr0
        printf '%s\n' "$argv"
        ssh $i -- $argv
    end
end
