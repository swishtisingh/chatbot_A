const clientId = import.meta.env.VITE_OAUTH2_PROXY_CLIENT_ID;
const authority = import.meta.env.VITE_OAUTH2_PROXY_OIDC_ISSUER_URL;
const redirectUri = import.meta.env.VITE_OAUTH2_PROXY_REDIRECT_URL;

export const authConfig = {
  redirectUri: import.meta.env.VITE_OAUTH2_PROXY_REDIRECT_URL,
  auth: {
    clientId: clientId,
    authority: authority,
    redirectUri: redirectUri,
    postLogoutRedirectUri: redirectUri + 'login',
    navigateToLoginRequestUrl: false
  },
  cache: {
    cacheLocation: "localStorage" as const,
    storeAuthStateInCookie: false,
  },
  scopes: ['user.read', 'profile', 'openid', 'email'],
};

export default authConfig;
