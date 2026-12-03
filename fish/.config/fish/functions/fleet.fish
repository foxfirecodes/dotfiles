function fleet
    if not test -f ~/.fleet
        echo "~/.fleet does not exist" >&1
        return 1
    end

    set -l input

    if not isatty stdin
        read -z input
    end

    for i in (cat ~/.fleet)
        tput setaf 2
        printf '[%s] ' "$i"
        tput sgr0
        printf '%s\n' "$argv"
        if set -q -l input
            printf '%s' $input | ssh $i -- $argv
        else
            ssh $i -- $argv
        end
    end
end
