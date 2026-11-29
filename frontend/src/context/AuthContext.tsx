import React, { createContext, useContext, useState, useEffect } from 'react';
import { api } from '../services/api';

export type UserRole =
  | 'developer'
  | 'admin'
  | 'manager'
  | 'lead'
  | 'employee'
  | 'TECH_LEAD'
  | 'JUNIOR_ANALYST'
  | 'PRODUCT_MANAGER'
  | 'JUNIOR_DEVELOPER'
  | 'ADMIN'
  | 'EMPLOYEE';

export interface DemoPersona {
  id: string;
  username: string;
  name: string;
  role: string;
  orgId: string;
  project: string;
  clearance: string;
  description: string;
  defaultPassword?: string;
}

export const DEMO_PERSONAS: DemoPersona[] = [
  {
    id: 'admin_a',
    username: 'admin_a',
    name: 'Alice Admin',
    role: 'ADMIN',
    orgId: 'Acme Engineering Corp',
    project: 'All Projects (Global)',
    clearance: 'RESTRICTED (Level 4)',
    description: 'System Administrator: manage users, policies, audit logs, and global project resources.',
    defaultPassword: 'MissingContext2026!',
  },
  {
    id: 'tech_lead_alpha',
    username: 'tech_lead_alpha',
    name: 'Tariq Vance',
    role: 'TECH_LEAD',
    orgId: 'Acme Engineering Corp',
    project: 'Project Alpha / Phoenix (Lead)',
    clearance: 'RESTRICTED (Level 4)',
    description: 'Tech Lead: can propose changes, read restricted CVE reports, and approve technical designs.',
    defaultPassword: 'MissingContext2026!',
  },
  {
    id: 'pm_alpha',
    username: 'pm_alpha',
    name: 'Paula Product',
    role: 'PRODUCT_MANAGER',
    orgId: 'Acme Engineering Corp',
    project: 'Project Alpha / Phoenix (Owner)',
    clearance: 'CONFIDENTIAL (Level 3)',
    description: 'Product Manager: can view confidential budgets, requirements, and propose roadmap decisions.',
    defaultPassword: 'MissingContext2026!',
  },
  {
    id: 'jr_dev_alpha',
    username: 'jr_dev_alpha',
    name: 'Dave Junior',
    role: 'JUNIOR_DEVELOPER',
    orgId: 'Acme Engineering Corp',
    project: 'Project Alpha / Phoenix (Dev)',
    clearance: 'INTERNAL (Level 2)',
    description: 'Junior Developer: can view internal code/specs; restricted from decision approvals and confidential data.',
    defaultPassword: 'MissingContext2026!',
  },
  {
    id: 'jr_analyst_alpha',
    username: 'jr_analyst_alpha',
    name: 'Anna Analyst',
    role: 'JUNIOR_ANALYST',
    orgId: 'Acme Engineering Corp',
    project: 'Project Alpha / Phoenix (Member)',
    clearance: 'INTERNAL (Level 2)',
    description: 'Junior Analyst: minimum necessary internal data; strictly denied on confidential & restricted records.',
    defaultPassword: 'MissingContext2026!',
  },
  {
    id: 'beta_user',
    username: 'beta_user',
    name: 'Ben Cedar / Beta',
    role: 'DEVELOPER',
    orgId: 'Acme Engineering Corp',
    project: 'Project Beta / Cedar (Only)',
    clearance: 'INTERNAL (Level 2)',
    description: 'Assigned to Cedar/Beta only: strictly denied on Phoenix and Atlas records (ABAC project isolation).',
    defaultPassword: 'MissingContext2026!',
  },
  {
    id: 'revoked_user',
    username: 'revoked_user',
    name: 'Ron Revoked (Disabled)',
    role: 'EMPLOYEE',
    orgId: 'Acme Engineering Corp',
    project: 'None',
    clearance: 'REVOKED',
    description: 'Deactivated User: testing fail-closed 401 rejection on disabled accounts.',
    defaultPassword: 'MissingContext2026!',
  },
];

interface AuthContextType {
  userId: string;
  role: string;
  orgId: string;
  token: string | null;
  user: any | null;
  isAuthenticated: boolean;
  currentPersona: DemoPersona | null;
  login: (username: string, password: string) => Promise<any>;
  logout: () => void;
  selectPersona: (personaId: string) => Promise<any>;
  setRole: (role: string) => void;
  setOrgId: (org: string) => void;
  setUserId: (id: string) => void;
}

const AuthContext = createContext<AuthContextType>({
  userId: 'admin_a',
  role: 'ADMIN',
  orgId: 'Acme Engineering Corp',
  token: null,
  user: null,
  isAuthenticated: false,
  currentPersona: DEMO_PERSONAS[0],
  login: async () => {},
  logout: () => {},
  selectPersona: async () => {},
  setRole: () => {},
  setOrgId: () => {},
  setUserId: () => {},
});

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [token, setToken] = useState<string | null>(() => localStorage.getItem('mc_token'));
  const [user, setUser] = useState<any | null>(() => {
    try {
      const u = localStorage.getItem('mc_user');
      return u ? JSON.parse(u) : null;
    } catch {
      return null;
    }
  });

  const [userId, setUserIdState] = useState<string>(() => user?.username || localStorage.getItem('mc_user_id') || 'admin_a');
  const [role, setRoleState] = useState<string>(() => user?.role || localStorage.getItem('mc_user_role') || 'ADMIN');
  const [orgId, setOrgIdState] = useState<string>(() => user?.organization_id || localStorage.getItem('mc_org_id') || 'Acme Engineering Corp');

  const isAuthenticated = Boolean(token);
  const currentPersona = DEMO_PERSONAS.find((p) => p.username === userId || p.id === userId) || null;

  // Synchronize ApiClient with active token and credentials
  useEffect(() => {
    if (token) {
      api.setAuth(role, userId, token);
    } else {
      api.setAuth(role, userId, null);
    }
  }, [token, role, userId]);

  // Validate active token on initial mount
  useEffect(() => {
    if (token) {
      api.getCurrentUser().catch((err: any) => {
        if (err.message && err.message.includes('401')) {
          logout();
        }
      });
    }
  }, []);

  const login = async (username: string, password: string) => {
    const res = await api.login(username, password);
    const accessToken = res.access_token;
    const userData = res.user;

    setToken(accessToken);
    setUser(userData);
    setUserIdState(userData.username);
    setRoleState(userData.role);
    setOrgIdState(userData.organization_id || 'Acme Engineering Corp');

    localStorage.setItem('mc_token', accessToken);
    localStorage.setItem('mc_user', JSON.stringify(userData));
    localStorage.setItem('mc_user_id', userData.username);
    localStorage.setItem('mc_user_role', userData.role);
    localStorage.setItem('mc_org_id', userData.organization_id || 'Acme Engineering Corp');

    api.setAuth(userData.role, userData.username, accessToken);
    return res;
  };

  const logout = () => {
    setToken(null);
    setUser(null);
    setUserIdState('anonymous');
    setRoleState('EMPLOYEE');
    setOrgIdState('Acme Engineering Corp');

    localStorage.removeItem('mc_token');
    localStorage.removeItem('mc_user');
    localStorage.removeItem('mc_user_id');
    localStorage.removeItem('mc_user_role');
    localStorage.removeItem('mc_org_id');

    api.setAuth('EMPLOYEE', 'anonymous', null);
  };

  const selectPersona = async (personaId: string) => {
    const p = DEMO_PERSONAS.find((item) => item.id === personaId || item.username === personaId);
    if (!p) throw new Error(`Unknown persona: ${personaId}`);
    return login(p.username, p.defaultPassword || 'MissingContext2026!');
  };

  const setRole = (newRole: string) => {
    setRoleState(newRole);
    localStorage.setItem('mc_user_role', newRole);
    api.setAuth(newRole, userId, token);
  };

  const setOrgId = (newOrg: string) => {
    setOrgIdState(newOrg);
    localStorage.setItem('mc_org_id', newOrg);
  };

  const setUserId = (newId: string) => {
    setUserIdState(newId);
    localStorage.setItem('mc_user_id', newId);
    api.setAuth(role, newId, token);
  };

  return (
    <AuthContext.Provider
      value={{
        userId,
        role,
        orgId,
        token,
        user,
        isAuthenticated,
        currentPersona,
        login,
        logout,
        selectPersona,
        setRole,
        setOrgId,
        setUserId,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => useContext(AuthContext);
