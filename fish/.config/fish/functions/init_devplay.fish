function init_devplay
    if type -q dp
        echo "devplay already installed" >&1
        return 1
    end

    if not count $argv
        echo "usage: init_devplay <remote repo path>" >&1
        return 1
    end

    if not scp $1/target/debug/dp /tmp/dp
        echo "failed to copy dp, check repo path; make sure you're providing the repo path and not the binary path" >&1
        return 1
    end

    echo "adding..."
    /tmp/dp add dp $1

    echo "installing..."
    /tmp/dp install dp

    echo installed
end
