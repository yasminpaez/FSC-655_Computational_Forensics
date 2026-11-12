# Tell me every prime number from 2 up to the number I type.
limit = int(input("Up to what number? "))
for number in range(2, limit + 1):
    is_prime = True
    for divisor in range(2, number):
        if number % divisor == 0:
            is_prime = False
    if is_prime:
        print(number)
