# Termux থেকে বিল্ড

রাউটারের কোনো পাসওয়ার্ড রিপো বা EXE-তে নেই; ইনস্টলের সময় অ্যাপ জিজ্ঞেস করে। আগে কখনো পাসওয়ার্ডসহ ফাইল GitHub-এ তুলে থাকলে রাউটারের পাসওয়ার্ড বদলে ফেলুন।

    termux-setup-storage
    pkg update && pkg install git gh python unzip openssl-tool
    gh auth login
    cd ~ && rm -rf LemurLab_Installer && unzip ~/storage/downloads/LemurLab_GitHub_Build.zip
    gh repo clone zubairhasan610-cyber/QManager-RM520N repo
    cd repo && git switch -c lemurlab-app

## সাইনিং কী (শুধু একবার, কপি করার পরে ও commit করার আগে)

    openssl genpkey -algorithm ed25519 -out ~/lemurlab_key.pem
    openssl pkey -in ~/lemurlab_key.pem -pubout -out update_pub.pem
    gh secret set SIGNING_KEY < ~/lemurlab_key.pem

`lemurlab_key.pem` কখনো রিপোতে দেবেন না, নিরাপদে ব্যাকআপ রাখুন। হারালে পুরনো অ্যাপ আর আপডেট নেবে না।

## ইনস্টলের পরের রাউটার পাসওয়ার্ড
নিচের কমান্ড চালিয়ে প্রম্পটে পাসওয়ার্ডটি দিন (কমান্ডে বা কোনো ফাইলে লিখবেন না):

    gh secret set ROUTER_NEW_PW

এরপর বিল্ড করা EXE শুধু বর্তমান পাসওয়ার্ড চাইবে। মনে রাখুন, EXE থেকে এই পাসওয়ার্ড বের করা সম্ভব।

## ফাইল কপি
রিপোতে আগে থেকে একই নামের ফাইল থাকলে সেটা বদলে যাবে, তাই আগে দেখে নিন:

    (cd ../LemurLab_Installer && find . -type f) | while read f; do [ -e "$f" ] && echo "আছে: $f"; done
    cp -r ../LemurLab_Installer/. .
    git status
    git add qm_app.py release.py requirements.txt PACKAGE_VERSION update_pub.pem VERSION SHA256SUMS.txt qm_s.tar.gz qm_u.tar.gz original tests docs .github .gitattributes .gitignore
    git commit -m "LemurLab 1.2.0"
    git push -u origin lemurlab-app
    gh pr create --fill

PR-এ বিল্ড সবুজ হলে EXE নামান:

    gh run watch
    gh run download -n LemurLab

রাউটারে পরীক্ষা সফল হলে তবেই merge করে রিলিজ দিন:

    gh pr merge --merge
    git switch main && git pull
    git tag v1.2.0 && git push origin v1.2.0

## নতুন রাউটার প্যাকেজ
`qm_u.tar.gz` বদলান, `sha256sum qm_s.tar.gz qm_u.tar.gz > SHA256SUMS.txt` চালান, `PACKAGE_VERSION` ও `VERSION` বাড়ান, তারপর নতুন ট্যাগ দিন।

## সীমাবদ্ধতা
- অ্যাপের আপডেট চেক কাজ করতে রিপো public হতে হবে।
- Telnet এনক্রিপ্টেড নয়; শুধু নিজের LAN থেকে ইনস্টল করুন।
- EXE-তে Windows code-signing নেই, তাই SmartScreen সতর্ক করতে পারে।
- U থেকে U ব্যর্থ হলে পুরনো U ফেরানো হয় না। QL SDK যুক্ত করা হয়নি।
