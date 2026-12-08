LANGUAGES = {
    "python": {"name":"Python","judge0_id":71,"extension":"py","monaco":"python","local":True,"compile":None,"run":["python3","{file}"]},
    "javascript": {"name":"JavaScript","judge0_id":63,"extension":"js","monaco":"javascript","local":True,"compile":None,"run":["node","{file}"]},
    "typescript": {"name":"TypeScript","judge0_id":74,"extension":"ts","monaco":"typescript","local":True,"compile":["npx","--yes","tsc","{file}","--outDir","{dir}/out","--module","commonjs"],"run":["node","{dir}/out/main.js"]},
    "c": {"name":"C (GCC)","judge0_id":50,"extension":"c","monaco":"c","local":True,"compile":["gcc","-O2","-std=c11","{file}","-o","{dir}/a.out","-lm"],"run":["{dir}/a.out"]},
    "cpp": {"name":"C++","judge0_id":54,"extension":"cpp","monaco":"cpp","local":True,"compile":["g++","-O2","-std=c++17","{file}","-o","{dir}/a.out"],"run":["{dir}/a.out"]},
    "java": {"name":"Java","judge0_id":62,"extension":"java","monaco":"java","local":False,"compile":["javac","{file}"],"run":["java","-cp","{dir}","Main"]},
    "kotlin": {"name":"Kotlin","judge0_id":78,"extension":"kt","monaco":"kotlin","local":False,"compile":None,"run":None},
    "rust": {"name":"Rust","judge0_id":73,"extension":"rs","monaco":"rust","local":False,"compile":["rustc","{file}","-o","{dir}/a.out"],"run":["{dir}/a.out"]},
    "go": {"name":"Go","judge0_id":60,"extension":"go","monaco":"go","local":False,"compile":None,"run":["go","run","{file}"]},
    "php": {"name":"PHP","judge0_id":68,"extension":"php","monaco":"php","local":False,"compile":None,"run":["php","{file}"]},
    "ruby": {"name":"Ruby","judge0_id":72,"extension":"rb","monaco":"ruby","local":False,"compile":None,"run":["ruby","{file}"]},
    "lua": {"name":"Lua","judge0_id":64,"extension":"lua","monaco":"lua","local":False,"compile":None,"run":["lua","{file}"]},
    "bash": {"name":"Bash","judge0_id":46,"extension":"sh","monaco":"shell","local":True,"compile":None,"run":["bash","{file}"]},
    "html": {"name":"HTML/CSS","judge0_id":None,"extension":"html","monaco":"html","local":False,"compile":None,"run":None,"preview":True},
}
ALIASES={"c++":"cpp","cplusplus":"cpp","js":"javascript","ts":"typescript","py":"python","sh":"bash","shell":"bash","html/css":"html","css":"html"}
def normalize(lang:str)->str:
    k=(lang or "python").strip().lower()
    return ALIASES.get(k,k)
def get_language(lang:str):
    return LANGUAGES.get(normalize(lang))
