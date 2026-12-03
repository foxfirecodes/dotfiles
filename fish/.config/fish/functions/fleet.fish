function fleet
    set -l ConnectTimeout $CONNECT_TIMEOUT
    if test -z "$ConnectTimeout"
        set ConnectTimeout 5
    end

    function _fleet_ssh_failure
        set -l exit_status $status
        tput setaf 1
        printf '%s exited with status %s\n' "$argv[1]" "$exit_status" >&1
        tput sgr0
    end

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
            printf '%s' $input | ssh -o "ConnectTimeout=$ConnectTimeout" $i -- $argv || _fleet_ssh_failure "$i"
        else
            ssh -o "ConnectTimeout=$ConnectTimeout" $i -- $argv || _fleet_ssh_failure "$i"
        end

    end

    functions -e _fleet_ssh_failure
end
