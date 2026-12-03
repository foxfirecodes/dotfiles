function fleet_pull
    set -l command "bash -c 'start_dir=\"\$PWD\"; $(string join '; ' 'cd $start_dir && cd '$argv' && git pull')'"
    fleet $command
end
