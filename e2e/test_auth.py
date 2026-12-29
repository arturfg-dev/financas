"""Firefox, real Uvicorn, no bypass of authentication or financial isolation."""

from webdriver import Browser


def test_auth_cookie_and_logout_in_browser(
    browser: Browser, login_credentials: tuple[str, str]
) -> None:
    browser.visit("/")
    result = browser.js(
        """
        const [email,password] = arguments;
        return (async () => {
          const api='/api/v1/auth';
          const challenge=async()=> (await (await fetch(api+'/csrf')).json()).csrf_token;
          const pre=await challenge();
          const login=await fetch(api+'/login',{method:'POST', headers:{'Content-Type':'application/json','X-CSRF-Token':pre}, body:JSON.stringify({email,password})});
          const authenticated=await challenge();
          const profile=await fetch(api+'/me');
          const noToken=await fetch(api+'/logout',{method:'POST'});
          const stale=await fetch(api+'/logout',{method:'POST',headers:{'X-CSRF-Token':pre}});
          const ledger=await fetch('/api/v1/accounts');
          const hidden=document.cookie==="";
          const logout=await fetch(api+'/logout',{method:'POST',headers:{'X-CSRF-Token':authenticated}});
          const after=await fetch(api+'/me');
          const privateAfter=await fetch('/api/v1/accounts');
          return [login.status, profile.status, noToken.status, stale.status, ledger.status,
              authenticated!==pre,hidden,logout.status,after.status,privateAfter.status,localStorage.length,sessionStorage.length];
        })()
    """,
        *login_credentials,
    )
    assert result == [200, 200, 403, 403, 200, True, True, 204, 401, 401, 0, 0]


def test_grants_in_firefox(
    browser: Browser, login_credentials: tuple[str, str]
) -> None:
    import secrets

    browser.visit("/")
    result = browser.js(
        """
        const [owner,pass,first,second]=arguments;
        return (async()=>{
            const root="/api/v1",email="invited@example.org";
            const get=async path=> (await fetch(root+path)).json();
            const post=async (path,data)=>{
                const token=(await get("/auth/csrf")).csrf_token;
                return fetch(root+path,{method:"POST",headers:{"Content-Type":"application/json","X-CSRF-Token":token},body:JSON.stringify(data)});
            };
            const login=(email,password)=>post("/auth/login",{email,password});
            const secret=async answer=>new URL((await answer.json()).link).hash.split("=")[1];
            await login(owner,pass);
            const token=await secret(await post("/admin/invitations",{email}));
            await post("/auth/logout");
            const signup=await post("/auth/register",{email,display_name:"Sintético",password:first,token});
            const member=await login(email,first);
            const profile=await member.json();
            const denied=await fetch(root+"/admin/users");
            const accounts=await get("/accounts");
            await post("/auth/logout");
            await login(owner,pass);
            const reset=await secret(await post("/admin/users/"+profile.id+"/password-reset"));
            await post("/auth/logout");
            const body={token:reset,new_password:second};
            const changed=await post("/auth/reset-password",body);
            const replay=await post("/auth/reset-password",body);
            const final=await login(email,second);
            return [signup.status,profile.role,denied.status,accounts.length,changed.status,replay.status,final.status,localStorage.length,sessionStorage.length];
        })()
    """,
        *login_credentials,
        secrets.token_urlsafe(22),
        secrets.token_urlsafe(22),
    )
    assert result == [201, "user", 403, 0, 204, 400, 200, 0, 0]
