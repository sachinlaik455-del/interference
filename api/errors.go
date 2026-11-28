package main

import (
	"net/http"

	"github.com/gin-gonic/gin"
)

type apiError struct {
	Status  int    `json:"-"`
	Code    string `json:"code"`
	Message string `json:"message"`
}

func (e *apiError) Error() string { return e.Code + ": " + e.Message }

func fail(c *gin.Context, status int, code, message string) {
	c.AbortWithStatusJSON(status, gin.H{"error": gin.H{"code": code, "message": message}})
}

func failErr(c *gin.Context, e *apiError) { fail(c, e.Status, e.Code, e.Message) }

func abortErr(c *gin.Context, e *apiError) { fail(c, e.Status, e.Code, e.Message) }

var errUnauthenticated = &apiError{http.StatusUnauthorized, "unauthenticated", "Sign in required."}
var errNotFound = &apiError{http.StatusNotFound, "not_found", "Resource not found."}
var errForbidden = &apiError{http.StatusForbidden, "forbidden", "Not allowed."}
