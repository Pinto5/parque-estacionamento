//npm init -y
//npm i -D vite


import { defineConfig } from 'vite';

export default defineConfig({
  server: {
    proxy: {
      '/gp': {
        target: 'http://192.168.233.151:8080',
        changeOrigin: true,
        rewrite: p => p.replace(/^\/gp/, '')    //remove o prefixo /gp
      }
    }
  }
});



//Necessário para conseguir fazer fetch da porta 6666, criando um proxy com vite