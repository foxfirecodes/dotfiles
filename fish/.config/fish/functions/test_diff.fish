function test_diff
    if test -z "$argv[1]"
        echo "Usage: test_diff <branch> [base]" >&2
        return 1
    end

    set -l branch $argv[1]
    set -l target $argv[2]
    test -z "$target" && set -l target main

    git diff --numstat --merge-base $target $branch | awk '{
        if (match($0, "\.test") || match($0, "__tests__")) {
            test_add += $1; test_del += $2;
        } else {
            non_test_add += $1; non_test_del += $2;
        }
    } END {
        print "Test: \033[32m+" test_add " \033[31m-" test_del "\033[0m";
        print "Non test: \033[32m+" non_test_add " \033[31m-" non_test_del "\033[0m";
    }'
end
