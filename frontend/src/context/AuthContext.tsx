import React, { createContext, useContext, useState, useEffect } from 'react';
import { api } from '../services/api';

export type UserRole = 'developer' | 'admin' | 'manager' | 'lead' | 'employee';

interface AuthContextType {
  userId: string;
  role: UserRole;
  orgId: string;
  setRole: (role: UserRole) => void;
  setOrgId: (org: string) => void;
  setUserId: (id: string) => void;
}

const AuthContext = createContext<AuthContextType>({
  userId: 'dev_user',
  role: 'developer',
  orgId: 'default_org',
  setRole: () => {},
  setOrgId: () => {},
  setUserId: () => {},
});

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [userId, setUserId] = useState<string>(() => localStorage.getItem('mc_user_id') || 'dev_user');
  const [role, setRoleState] = useState<UserRole>(() => (localStorage.getItem('mc_user_role') as UserRole) || 'developer');
  const [orgId, setOrgIdState] = useState<string>(() => localStorage.getItem('mc_org_id') || 'Acme Engineering Corp');

  useEffect(() => {
    api.setAuth(role, userId);
  }, [role, userId]);

  const setRole = (newRole: UserRole) => {
    setRoleState(newRole);
    localStorage.setItem('mc_user_role', newRole);
    api.setAuth(newRole, userId);
  };

  const setOrgId = (newOrg: string) => {
    setOrgIdState(newOrg);
    localStorage.setItem('mc_org_id', newOrg);
  };

  const updateUserId = (newId: string) => {
    setUserId(newId);
    localStorage.setItem('mc_user_id', newId);
    api.setAuth(role, newId);
  };

  return (
    <AuthContext.Provider
      value={{
        userId,
        role,
        orgId,
        setRole,
        setOrgId,
        setUserId: updateUserId,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => useContext(AuthContext);
