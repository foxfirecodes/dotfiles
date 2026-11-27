function init_devplay
    if type -q dp
        echo "devplay already installed" >&1
        return 1
    end

    if not count $argv >/dev/null
        echo "usage: init_devplay <remote repo path>" >&1
        return 1
    end

    if not scp $argv[1]/target/debug/dp /tmp/dp
        echo "failed to copy dp, check repo path; make sure you're providing the repo path and not the binary path" >&1
        return 1
    end

    echo "adding..."
    /tmp/dp add dp $argv[1]

    echo "installing..."
    /tmp/dp install dp

    echo "cleaning up..."
    rm /tmp/dp

    echo installed
end
