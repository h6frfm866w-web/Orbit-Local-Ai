"""Nyvorra accounts (optional): sign in with email and password or Google, apply for Alpha, publish to Community.

Accounts live in the owner's free Supabase project. This file only talks to Supabase's public REST API with the
project's public (anon) key, so it can be in the app. Passwords are never seen or stored by Nyvorra: Supabase keeps
only a one-way hash. What people make, chat or search is never sent anywhere unless they press Publish.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from urllib.parse import quote, urlencode

import httpx

UA = {"User-Agent": "Nyvorra-accounts"}
USERNAME = re.compile(r"^[A-Za-z0-9_.-]{3,24}$")
KINDS = ("game", "studio", "motion", "picture", "code", "other")

# Run once in the Supabase SQL editor (Settings shows a Copy button). Row Level Security makes the rules:
# people read and change only their own profile and requests; Community posts are readable by signed-in people;
# admins (the "admins" table) can read profiles and requests, and decide requests.
SETUP_SQL = r"""-- Nyvorra accounts: run this once in Supabase (SQL Editor, New query, Run)
create table if not exists public.profiles (
  id uuid primary key references auth.users on delete cascade,
  username text unique not null,
  email text,
  created_at timestamptz not null default now(),
  last_seen timestamptz not null default now()
);
create table if not exists public.admins (user_id uuid primary key references auth.users on delete cascade);
create table if not exists public.alpha_requests (
  id bigint generated always as identity primary key,
  user_id uuid not null default auth.uid() references auth.users on delete cascade,
  username text, reason text check (char_length(reason) <= 1000), computer_id text,
  status text not null default 'waiting', code text,
  created_at timestamptz not null default now(), decided_at timestamptz
);
create table if not exists public.posts (
  id bigint generated always as identity primary key,
  user_id uuid not null default auth.uid() references auth.users on delete cascade,
  username text, kind text not null, title text not null check (char_length(title) <= 100),
  prompt text check (char_length(prompt) <= 4000), content text check (char_length(content) <= 900000),
  created_at timestamptz not null default now()
);

create or replace function public.is_admin() returns boolean language sql stable security definer set search_path = public
as $$ select exists(select 1 from public.admins where user_id = auth.uid()) $$;

create or replace function public.handle_new_user() returns trigger language plpgsql security definer set search_path = public
as $$
declare v text;
begin
  v := lower(regexp_replace(coalesce(nullif(new.raw_user_meta_data->>'username', ''), nullif(new.raw_user_meta_data->>'name', ''),
               split_part(new.email, '@', 1)), '[^A-Za-z0-9_.-]+', '-', 'g'));
  v := left(v, 20);
  if char_length(v) < 3 then v := v || 'user'; end if;
  if exists(select 1 from public.profiles where username = v) then v := left(v, 18) || '-' || substr(new.id::text, 1, 4); end if;
  insert into public.profiles (id, username, email) values (new.id, v, new.email) on conflict do nothing;
  return new;
end $$;
drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created after insert on auth.users for each row execute function public.handle_new_user();

-- posts and requests always carry the real username and owner, and requests always start as waiting
create or replace function public.fill_owner() returns trigger language plpgsql security definer set search_path = public
as $$
begin
  new.user_id := auth.uid();
  new.username := (select username from public.profiles where id = auth.uid());
  if tg_table_name = 'alpha_requests' then new.status := 'waiting'; new.code := null; new.decided_at := null; end if;
  return new;
end $$;
drop trigger if exists posts_owner on public.posts;
create trigger posts_owner before insert on public.posts for each row execute function public.fill_owner();
drop trigger if exists requests_owner on public.alpha_requests;
create trigger requests_owner before insert on public.alpha_requests for each row execute function public.fill_owner();

alter table public.profiles enable row level security;
alter table public.admins enable row level security;
alter table public.alpha_requests enable row level security;
alter table public.posts enable row level security;

drop policy if exists p_read on public.profiles;
create policy p_read on public.profiles for select using (id = auth.uid() or public.is_admin());
drop policy if exists p_update on public.profiles;
create policy p_update on public.profiles for update using (id = auth.uid()) with check (id = auth.uid());
revoke update on public.profiles from authenticated;
grant update (last_seen) on public.profiles to authenticated;

drop policy if exists a_read on public.admins;
create policy a_read on public.admins for select using (user_id = auth.uid());

drop policy if exists r_insert on public.alpha_requests;
create policy r_insert on public.alpha_requests for insert with check (auth.uid() is not null);
drop policy if exists r_read on public.alpha_requests;
create policy r_read on public.alpha_requests for select using (user_id = auth.uid() or public.is_admin());
drop policy if exists r_decide on public.alpha_requests;
create policy r_decide on public.alpha_requests for update using (public.is_admin()) with check (public.is_admin());

drop policy if exists s_read on public.posts;
create policy s_read on public.posts for select using (auth.uid() is not null);
drop policy if exists s_insert on public.posts;
create policy s_insert on public.posts for insert with check (auth.uid() is not null);
drop policy if exists s_delete on public.posts;
create policy s_delete on public.posts for delete using (user_id = auth.uid() or public.is_admin());

-- AFTER you have signed up in Nyvorra, make yourself the admin (put your own email in):
-- insert into public.admins (user_id) select id from auth.users where email = 'you@example.com';
"""


class AccountError(RuntimeError):
    pass


class Accounts:
    def __init__(self, data_dir: Path, get_config):
        self.file = data_dir / "account.json"
        self.get_config = get_config          # -> {"url": ..., "anon": ...} or {}
        try:
            self.sess = json.loads(self.file.read_text("utf-8"))
        except Exception:
            self.sess = {}

    # ---------------------------------------------------------------- basics
    def cfg(self) -> dict:
        c = self.get_config() or {}
        url = str(c.get("url") or "").strip().rstrip("/")
        anon = str(c.get("anon") or "").strip()
        ok = url.startswith("https://") or url.startswith("http://127.0.0.1:")     # the second form is only for tests
        return {"url": url, "anon": anon} if ok and anon else {}

    def configured(self) -> bool:
        return bool(self.cfg())

    def _save(self):
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.sess), "utf-8")
        tmp.replace(self.file)

    def _h(self, token: str | None = None, extra: dict | None = None) -> dict:
        c = self.cfg()
        h = {"apikey": c["anon"], "Authorization": f"Bearer {token or c['anon']}", "Content-Type": "application/json", **UA}
        h.update(extra or {})
        return h

    @staticmethod
    def _err(r: httpx.Response) -> str:
        try:
            d = r.json()
        except Exception:
            return f"The account service answered {r.status_code}."
        msg = d.get("msg") or d.get("error_description") or d.get("message") or d.get("error") or ""
        friendly = {"Invalid login credentials": "Wrong email or password.",
                    "User already registered": "There's already an account with that email. Try signing in.",
                    "Email not confirmed": "Check your email and click the link to confirm your account first."}
        return friendly.get(msg, msg or f"The account service answered {r.status_code}.")

    async def _req(self, method: str, path: str, token: str | None = None, **kw):
        c = self.cfg()
        if not c:
            raise AccountError("Accounts aren't set up yet.")
        headers = self._h(token, kw.pop("headers", None))
        try:
            async with httpx.AsyncClient(timeout=20) as cl:
                r = await cl.request(method, c["url"] + path, headers=headers, **kw)
        except httpx.HTTPError as e:
            raise AccountError(f"Couldn't reach the account service ({type(e).__name__}). Check the internet.")
        return r

    def _keep(self, d: dict):
        self.sess = {"access_token": d.get("access_token"), "refresh_token": d.get("refresh_token"),
                     "expires_at": time.time() + float(d.get("expires_in") or 3600) - 60, "user": d.get("user") or self.sess.get("user")}
        self._save()

    async def token(self) -> str | None:
        """A fresh access token, or None when signed out."""
        if not self.sess.get("refresh_token"):
            return None
        if time.time() < float(self.sess.get("expires_at") or 0):
            return self.sess["access_token"]
        r = await self._req("POST", "/auth/v1/token?grant_type=refresh_token", json={"refresh_token": self.sess["refresh_token"]})
        if r.status_code != 200:
            self.sess = {}
            self._save()
            return None
        self._keep(r.json())
        return self.sess["access_token"]

    # ---------------------------------------------------------------- signing in
    async def signup(self, email: str, password: str, username: str) -> dict:
        if not USERNAME.match(username or ""):
            raise AccountError("Pick a username of 3-24 letters, numbers, dots, dashes or underscores.")
        if len(password or "") < 8:
            raise AccountError("Use a password of at least 8 characters.")
        r = await self._req("POST", "/auth/v1/signup", json={"email": email, "password": password, "data": {"username": username}})
        if r.status_code not in (200, 201):
            raise AccountError(self._err(r))
        d = r.json()
        if d.get("access_token"):
            self._keep(d)
            return {"signed_in": True}
        return {"signed_in": False, "confirm": True}

    async def login(self, email: str, password: str) -> dict:
        r = await self._req("POST", "/auth/v1/token?grant_type=password", json={"email": email, "password": password})
        if r.status_code != 200:
            raise AccountError(self._err(r))
        self._keep(r.json())
        return {"signed_in": True}

    def google_url(self, redirect: str) -> str:
        c = self.cfg()
        if not c:
            raise AccountError("Accounts aren't set up yet.")
        return c["url"] + "/auth/v1/authorize?" + urlencode({"provider": "google", "redirect_to": redirect})

    async def take_session(self, access: str, refresh: str, expires_in) -> dict:
        r = await self._req("GET", "/auth/v1/user", token=access)
        if r.status_code != 200:
            raise AccountError("That sign-in didn't work. Try again.")
        self._keep({"access_token": access, "refresh_token": refresh, "expires_in": expires_in, "user": r.json()})
        return {"signed_in": True}

    async def set_password(self, password: str) -> None:
        if len(password or "") < 8:
            raise AccountError("Use a password of at least 8 characters.")
        tok = await self.token()
        if not tok:
            raise AccountError("Open the reset link from your email again.")
        r = await self._req("PUT", "/auth/v1/user", token=tok, json={"password": password})
        if r.status_code != 200:
            raise AccountError(self._err(r))

    async def send_reset(self, email: str, redirect: str) -> None:
        r = await self._req("POST", "/auth/v1/recover?" + urlencode({"redirect_to": redirect}), json={"email": email})
        if r.status_code not in (200, 204):
            raise AccountError(self._err(r))

    async def logout(self) -> None:
        tok = await self.token()
        if tok:
            try:
                await self._req("POST", "/auth/v1/logout", token=tok)
            except AccountError:
                pass
        self.sess = {}
        self._save()

    # ---------------------------------------------------------------- data
    async def rest(self, method: str, table_query: str, body=None, prefer: str | None = None):
        tok = await self.token()
        if not tok:
            raise AccountError("Sign in first.")
        r = await self._req(method, "/rest/v1/" + table_query, token=tok, json=body,
                            headers={"Prefer": prefer} if prefer else None)
        if r.status_code >= 400:
            raise AccountError(self._err(r))
        return r.json() if r.content else None

    async def me(self) -> dict | None:
        tok = await self.token()
        if not tok:
            return None
        u = self.sess.get("user") or {}
        uid = u.get("id")
        prof = await self.rest("GET", f"profiles?id=eq.{uid}&select=username,email,created_at")
        try:
            await self.rest("PATCH", f"profiles?id=eq.{uid}", {"last_seen": "now"})
        except AccountError:
            pass
        admin = await self.rest("GET", f"admins?user_id=eq.{uid}&select=user_id")
        reqs = await self.rest("GET", f"alpha_requests?user_id=eq.{uid}&select=id,status,code,created_at,decided_at&order=id.desc&limit=1")
        p = (prof or [{}])[0]
        return {"id": uid, "email": u.get("email") or p.get("email"), "username": p.get("username") or "",
                "provider": ((u.get("app_metadata") or {}).get("provider") or "email"), "is_admin": bool(admin),
                "alpha": (reqs or [None])[0]}


def search_filter(q: str) -> str:
    q = re.sub(r"[^A-Za-z0-9@._+\- ]", "", q or "").strip()[:60]
    if not q:
        return ""
    v = quote(f"*{q}*", safe="*@.")
    return f"&or=(username.ilike.{v},email.ilike.{v})"
